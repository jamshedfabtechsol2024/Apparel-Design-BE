from rest_framework import serializers
from rest_framework.validators import ValidationError
from app import models
from app.tasks import send_welcome_otp
from django.contrib.auth import get_user_model
from datetime import timedelta
from django.utils import timezone
from drf_writable_nested import WritableNestedModelSerializer

User = get_user_model()

class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)

class UserSerializer(serializers.ModelSerializer):
    confirm_password = serializers.CharField(write_only=True)
    class Meta:
        model = User
        fields = [
            'id',
            'first_name',
            'last_name',
            'phone_number',
            'email',
            'password',
            'confirm_password',
            'consent',
            ]
        extra_kwargs = {
                'password': {'write_only': True},
            }

    def validate(self, attrs):
        if attrs.get('password') != attrs.get('confirm_password'):
            raise ValidationError({'confirm_password': 'passwords do not match'})
    
        if attrs.get('consent') == False:
            raise ValidationError({'consent': 'You must accept terms and conditions to continue.'})
        
        return attrs
    
    def create(self, validated_data):
        password = validated_data.pop('password')
        validated_data.pop('confirm_password')
        user = User(**validated_data)
        user.set_password(password)
        user.username = user.email
        user.is_active = False
        user.save()
        if user.is_superuser:
            user.is_active = True
            user.save()
        else:
            send_welcome_otp.delay(user.id)
        return user
    


class ResendOTPSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def save(self, **kwargs):
        email = self.validated_data['email']
        try:
            user = User.objects.get(email=email)
            user.otp = ''
            user.otp_expiry = None
            send_welcome_otp.delay(user.id)
        except User.DoesNotExist:
            raise ValidationError(
                {'email': 'user with this email does not exist'},
                code='user_not_found'
                )
    


class VerifyOTPSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['email', 'otp']



class PasswordResetSerializer(serializers.Serializer):
    email = serializers.EmailField()



class PasswordResetConfirmSerializer(serializers.Serializer):
    uidb64 = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField()



class ChangePasswordSerializer(serializers.ModelSerializer):
    current_password = serializers.CharField()
    new_password = serializers.CharField()
    confirm_password = serializers.CharField()

    class Meta:
        model = User
        fields = [
            'current_password',
            'new_password',
            'confirm_password',
            ]
    
    def validate(self, attrs):

        user = self.instance
        
        if not user.check_password(attrs['current_password']):
            raise ValidationError({'current_password': 'current password is incorrect'})
        
        if attrs['new_password'] != attrs['confirm_password']:
            raise ValidationError({'confirm_password': 'passwords do not match'})

        return attrs
    
    def update(self, instance, validated_data):
        instance.set_password(validated_data['new_password'])
        instance.save()
        return instance



class PatchUserProfileSerializer(serializers.ModelSerializer):

    new_email = serializers.EmailField(required = False)
    new_phone_number = serializers.CharField(required = False)
    shipping_address = serializers.SerializerMethodField()
    # billing_address = serializers.SerializerMethodField()

    #shipping fields
    street_address = serializers.CharField(required=False)
    city = serializers.CharField(required=False)
    postal_code = serializers.CharField(required=False)
    province_state = serializers.CharField(required=False)


    class Meta:
        model = User
        fields = [
            'profile_picture',
            'first_name',
            'last_name',
            'new_email',
            'new_phone_number',
            'country',
            'shipping_address',
            'street_address',
            'city',
            'postal_code',
            'province_state'
        ]


    def get_shipping_address(self, instance):

        default = models.ShippingAddress.objects.filter(user=self.context['request'].user).first() 
        
        if default:
            return {
                'full_name': default.full_name,
                'phone_number': default.phone_number,
                'email': default.email,
                'street_address': default.street_address,
                'city': default.city,
                'postal_code': default.postal_code,
                'province_state': default.province_state,
                'country': default.country
            }
        return None
    

    # def get_billing_address(self, instance):

    #     default = models.BillingAddress.objects.filter(user=self.context['request'].user, is_default=True).first() #returns an instance or None

    #     if default:
    #         return {
    #             'full_name': default.full_name,
    #             'phone_number': default.phone_number,
    #             'email': default.email,
    #             'street_address': default.street_address,
    #             'city': default.city,
    #             'postal_code': default.postal_code,
    #             'province_state': default.province_state,
    #             'country': default.country
    #         }
    #     return None


    def update(self, instance, validated_data):

        updatable_fields = {
            'profile_picture': 'profile_picture',
            'first_name': 'first_name',
            'last_name': 'last_name',
            'country': 'country',
            'new_email': 'email',
            'new_phone_number': 'phone_number',
        }
        for new_fields, model_fields in updatable_fields.items():
            new_value = validated_data.pop(new_fields, None)
            if new_value is not None:
                setattr(instance, model_fields, new_value)


        # Extract shipping fields from validated_data if they exist
        shipping_fields = ['street_address', 'city', 'postal_code', 'province_state']
        shipping_data = {field: validated_data.pop(field, None) for field in shipping_fields}

        # If any shipping field is provided, proceed to create/update shipping address, else skip the logic written below
        if any(value is not None for value in shipping_data.values()):
            
            user = instance

            # shipping_address=models.ShippingAddress.objects.filter(user=user,is_default=True).first() === WILL BE USED IF WE CHANGE RELATION TO FK INSTEAD OF 1TO1
            
            
            shipping_address = getattr(user, 'shipping_address', None)

            if shipping_address:

                for field, value in shipping_data.items():
                    if value is not None:
                        setattr(shipping_address, field, value)

                shipping_address.full_name = f'{user.first_name} {user.last_name}'
                shipping_address.phone_number = user.phone_number
                shipping_address.email = user.email
                shipping_address.country = user.country
                shipping_address.save()
            
            else: 
                models.ShippingAddress.objects.create(
                    user=user,
                    full_name=f'{user.first_name} {user.last_name}',
                    phone_number=user.phone_number,
                    email=user.email,
                    street_address=shipping_data.get('street_address', ''),
                    city=shipping_data.get('city', ''),
                    postal_code=shipping_data.get('postal_code', ''),
                    province_state=shipping_data.get('province_state', ''),
                    country=user.country,
                )

        instance.save()
        return instance



class PatchUserNotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = [
            'order_confirmation_email',
            'payment_success_notification',
            'shipping_delivery_updates',
            'AI_design_approvals_alerts',
            'account_activity_alerts'
        ]


class ApparelProductImagesSerializer(serializers.ModelSerializer):

    class Meta:
        model = models.ApparelProductImages
        fields = ['id', 'image']


class ApparelProductSerializer(WritableNestedModelSerializer):
    
    product_images = ApparelProductImagesSerializer(many=True, required=False)
    price = serializers.CharField(source='pricing_rule.base_price', read_only=True)
    class Meta:
        model = models.ApparelProduct
        fields = [
            'id',
            'product_uid',
            'product_name',
            'printing_method',
            'sizes_available',
            'color_options',
            'description',
            'product_images',
            'price',
            'is_active',
            'created_at',
        ]
    
    def create(self, validated_data):
        # Extract images from request.FILES instead of validated_data
        request = self.context.get('request')
        product = super().create(validated_data)

        # Handle multiple files under the same key
        for img in request.FILES.getlist('images'):
            models.ApparelProductImages.objects.create(apparel_product=product, image=img)

        return product

    def update(self, instance, validated_data):
        request = self.context.get('request')
        instance = super().update(instance, validated_data)

        # Handle images to delete
        images_to_delete = request.data.getlist('delete_images')
        if images_to_delete:
            models.ApparelProductImages.objects.filter(
                id__in=images_to_delete,
                apparel_product=instance
            ).delete()

        # Handle new image uploads
        new_images = request.FILES.getlist('images')
        for img in new_images:
            models.ApparelProductImages.objects.create(apparel_product=instance, image=img)

        return instance

    def to_representation(self, instance):
        data = super().to_representation(instance)
        size = instance.sizes_available
        data['sizes_available'] = [
                {
                    'size_id': size.id,
                    'size_name': size.name
                }
                for size in instance.sizes_available.all()
            ]
        return data

class PricingRuleSerializer(serializers.ModelSerializer):

    class Meta:
        model = models.PricingRules
        fields = [
            'id',
            'apparel_product',
            'base_price',
            'logo_design_cost',
        ]

class ListPricingRuleSerializer(serializers.ModelSerializer):

    product_image = serializers.SerializerMethodField()
    class Meta:
        model = models.PricingRules
        fields = [
            'id',
            'apparel_product',
            'product_image',
            'base_price',
            'logo_design_cost',
        ]
    
    def get_product_image(self, obj):
        request = self.context.get('request')
        product_image = obj.apparel_product.product_images.first()
        if product_image and request:
            return request.build_absolute_uri(product_image.image.url)
        return None

    def to_representation(self, instance):
        data = super().to_representation(instance)
        apparel = instance.apparel_product
        data['apparel_product'] = apparel.product_name
        return data


class SizeSerializer(serializers.ModelSerializer):
    class Meta:
        model = models.Size
        fields = '__all__'
        ordering = ['name']


class UserDesignCanvasImagesSerializer(serializers.ModelSerializer):
    class Meta:
        model = models.UserDesignCanvasImages
        fields = ['id', 'image'] 

class UserDesignSerializer(WritableNestedModelSerializer):
    order_quantity = serializers.IntegerField(write_only=True, required=False)
    product_images = serializers.SerializerMethodField()
    canvas_images = UserDesignCanvasImagesSerializer(many=True, read_only=True)
    canvas_image = serializers.ListField(
        child=serializers.ImageField(),
        write_only=True,
        required=False,
        help_text="Upload multiple canvas images here"
    )
    sizes_available = serializers.SerializerMethodField(source='apparel.sizes_available', read_only=True)

    class Meta:
        model = models.UserDesign
        fields = [
            'id',
            'product_images',
            'canvas_images',  # read-only
            'canvas_image',  # write-only
            'user', 
            'apparel',
            'design_category',
            'design_type',
            'prompt',
            'style',
            'shirt_size',
            'sizes_available',
            'color',
            'created_at',
            'is_draft',
            'order_quantity',
            'logo_quantity',
            'design_cost',
        ]
        read_only_fields = ['user', 'created_at']
    
    def get_sizes_available(self, obj):
        if not obj.apparel:
            return []
        return [{'size_id': size.id, 'size_name': size.name} for size in obj.apparel.sizes_available.all()]

    def get_product_images(self, obj):
        if not obj.apparel:
            return []
        return [img.image.url for img in obj.apparel.product_images.all() if img.image]
    

    def create(self, validated_data):
        user = self.context['request'].user
        validated_data['user'] = user

        # Pop the new canvas images
        canvas_images_data = validated_data.pop('canvas_image', [])

        quantity = validated_data.pop('order_quantity', None)

        # Draft / non-draft validation
        if not validated_data.get('is_draft', True):
            if not hasattr(user, 'shipping_address'):
                raise serializers.ValidationError({'detail': 'Shipping address not found.'})
            if quantity is None:
                raise serializers.ValidationError({'detail': 'Quantity is required when ordering a design.'})

        # Save the design
        design = super().create(validated_data)

        # Save the canvas images
        for img in canvas_images_data:
            models.UserDesignCanvasImages.objects.create(user_design=design, image=img)

        # Auto-create order if not draft
        if not design.is_draft:
            order = models.Order.objects.create(
                user=user,
                user_design=design,
                shipping_address=user.shipping_address,
                design_type=design.design_type,
                apparel=design.apparel,
                color=design.color,
                print_method=design.style,
                quantity=quantity,
                estimated_delivery_date=timezone.now() + timedelta(days=5),
                subtotal=0,
            )
            if user.order_confirmation_email:
                models.Notifications.objects.create(
                    user=user,
                    title=f"Order {order.order_id} created for Design {design.id}",
                    message=f"Your order for {design.apparel.product_name} with ID: {order.order_id} has been created successfully. \nPlease pay to confirm this order."
                )

        return design


class OrderFromDraftSerializer(serializers.Serializer):
    user_design_id = serializers.IntegerField()
    sizes = serializers.DictField(
        child=serializers.IntegerField(min_value=0),
        allow_empty=False,
    )

    def validate(self, data):
        user_design_id = data['user_design_id']

        try:
            design = models.UserDesign.objects.get(id=user_design_id)
        except models.UserDesign.DoesNotExist:
            raise serializers.ValidationError("Invalid design ID")

        valid_sizes = set(design.apparel.sizes_available.values_list("name", flat=True))
        total_quantity = 0
        for size_name, qty in data["sizes"].items():
            if size_name not in valid_sizes:
                raise serializers.ValidationError(f'Invalid size: {size_name}')
            total_quantity += qty
        if total_quantity < 1:
            raise serializers.ValidationError("Quantity must be ≥ 1")

        return data


class ShippingAddressSerializer(serializers.ModelSerializer):

    class Meta:
        model = models.ShippingAddress
        fields = '__all__'
        read_only_fields = ['user']
    
    def create(self, validated_data):
        validated_data['user'] = self.context['request'].user
        return super().create(validated_data)



class BillingAddressSerializer(serializers.ModelSerializer):

    class Meta:
        model = models.BillingAddress
        fields = '__all__'
        read_only_fields = ['user']
    
    def create(self, validated_data):
        validated_data['user'] = self.context['request'].user
        return super().create(validated_data)



class OrderCreateSerializer(serializers.ModelSerializer):

    class Meta:
        model = models.Order
        fields = [
            'id',
            'user',
            'user_design',
            'shipping_address',
            'order_id',
            'design_type',
            'apparel',
            'color',
            'print_method',
            'quantity',
            'date',
            'payment',
            'order_status',
            'order_tracking_status',
            'subtotal',
            'created_at',
            'estimated_delivery_date'
        ]
        read_only_fields = [
            'user',
            'order_id',
            'design_type',
            'color',
            'print_method',
            'subtotal',
        ]
    
    
    def create(self, validated_data):

        user = self.context['request'].user
        user_design = validated_data.get('user_design')
        apparel = validated_data.get('apparel')

        validated_data['user'] = user
        validated_data['design_type'] = user_design.design_type
        validated_data['color'] = apparel.color_options
        validated_data['print_method'] = apparel.print_method
        validated_data['estimated_delivery_date'] = timezone.now().date() + timedelta(days=5)

        return models.Order.objects.create(**validated_data)



class OrderListSerializer(serializers.ModelSerializer):
    size = serializers.SerializerMethodField()
    class Meta:
        model = models.Order
        fields = [
            "id",
            "user",
            "user_design",
            "shipping_address",
            "order_id",
            "design_type",
            "apparel",
            "color",
            "print_method",
            "size",
            "quantity",
            "date",
            "payment",
            "order_status",
            "order_tracking_status",
            "subtotal",
            "is_active",
            "created_at",
            "estimated_delivery_date"
        ]

    def get_size(self, obj):
        items = obj.items.all()
        return {item.size.name: item.quantity for item in items}
class ViewUserOrderDetailsSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source ='user.first_name' ,read_only = True)
    email = serializers.CharField(source = 'user.email' ,read_only = True)
    phone_no = serializers.CharField(source = 'user.phone_number' ,read_only = True)
    billing_address = serializers.CharField(source ='user.billing_address' , read_only = True)
    color = serializers.CharField(source = 'user_design.color' , read_only = True)
    size = serializers.SerializerMethodField()
    per_unit_price = serializers.CharField(source = 'apparel.product.base_price', read_only=True)
    apparel_name = serializers.CharField(source = 'apparel.product_name', read_only=True)
    canvas_images = serializers.SerializerMethodField()

    class Meta:
        model = models.Order
        fields = [
            'id',
            'order_id',
            'customer_name',
            'phone_no',
            'email',
            'shipping_address',
            'billing_address',
            'created_at',
            'quantity',
            'estimated_delivery_date',
            'order_status',
            'canvas_images',
            'apparel_name',
            'color',
            'size',
            'payment',
            'per_unit_price',
            'subtotal',
            ]
        
    def get_size(self, obj):
        items = obj.items.all()  # OrderItem instances
        return {item.size.name: item.quantity for item in items}
    
    def get_canvas_images(self, obj):
        return [img.image.url for img in obj.user_design.canvas_images.all()]
    

    def to_representation(self, instance):

        data = super().to_representation(instance)
        user = instance.shipping_address

        data['shipping_address'] = {
            'full_name': user.full_name,
            'phone_number': user.phone_number,
            'email': user.email,
            'street_address': user.street_address,
            'city': user.city,
            'postal_code': user.postal_code,
            'province_state': user.province_state,
            'country': user.country
        }
        return data


#MS work------------------------------------DASHBOARD APIS----------------------------------------

class UserOrderSerializer(serializers.ModelSerializer):
    profile_picture = serializers.CharField(source = 'user.profile_picture' ,read_only = True)
    full_name = serializers.CharField(source = 'user.get_full_name', read_only=True)
    apparel_name = serializers.CharField(source = 'apparel.product_name' , read_only = True)

    class Meta:
        model = models.Order
        fields = [
            'id',
            'profile_picture',
            'full_name',
            'design_type',
            'apparel_name',
            'print_method',
            'quantity',
            'created_at',
            'payment',
            'order_status'
        ]
    

class ListOrderSerializer(serializers.ModelSerializer):
    apparel_name = serializers.CharField(source='apparel.product_name', read_only=True)
    print_method = serializers.CharField(source='apparel.printing_method', read_only=True)

    
    class Meta:
        model = models.Order
        fields =[
            'id',
            'order_id',
            'design_type',
            'apparel_name',
            'color',
            'print_method',
            'quantity',
            'created_at',
            'payment',
            'order_status'
            ]


    
class TrackOrderSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source ='user.first_name' ,read_only = True)
    email = serializers.CharField(source = 'user.email' ,read_only = True)
    phone_no = serializers.CharField(source = 'user.phone_number' ,read_only = True)
    billing_address = serializers.CharField(source ='user.billing_address' , read_only = True)
    is_active = serializers.BooleanField(source = 'user.is_active' , read_only = True)
    apparel_type = serializers.CharField(source = 'user_design.apparel' , read_only = True)
    print_method = serializers.CharField(source ='user_design.style' ,read_only = True)
    color = serializers.CharField(source = 'user_design.color' , read_only = True)
    size = serializers.CharField(source = 'user_design.shirt_size' , read_only = True)
    canvas_images = serializers.SerializerMethodField()
    size = serializers.SerializerMethodField()

    class Meta:
        model = models.Order
        fields = [
            'id',
            'order_id',
            'customer_name',
            'email',
            'phone_no',
            'billing_address',
            'is_active',
            'apparel_type',
            'print_method',
            'color',
            'size',
            'quantity',
            'created_at',
            'order_status',
            'payment',
            'subtotal',
            'canvas_images',
            ]
    
    def get_size(self, obj):
        items = obj.items.all()  # OrderItem instances
        return {item.size.name: item.quantity for item in items}
        
    def get_canvas_images(self, obj):
        return [img.image.url for img in obj.user_design.canvas_images.all()]
    
        
    def to_representation(self, instance):
        data = super().to_representation(instance)
        user = instance.shipping_address

        data['shipping_address'] = {
            'full_name': user.full_name,
            'phone_number': user.phone_number,
            'email': user.email,
            'street_address': user.street_address,
            'city': user.city,
            'postal_code': user.postal_code,
            'province_state': user.province_state,
            'country': user.country
        }

        return data
 

class ListUserSerializer(serializers.ModelSerializer):
    design_type = serializers.CharField(source='product.design_type', read_only=True)
    total_orders = serializers.SerializerMethodField()
    full_name = serializers.ReadOnlyField(source="get_full_name")
    profile_picture = serializers.CharField(source = 'user.profile_picture' ,read_only = True)
    
    class Meta:
        model = models.User
        fields = [
            'id',
            'user_id',
            'full_name',
            'profile_picture',
            'email',
            'is_active',
            'last_login',
            'design_type',
            'total_orders'

        ]
    def get_total_orders(self , obj):
        return obj.user_orders.count()

class ViewUserSerializer(serializers.ModelSerializer):

    class Meta:
        model = models.User
        fields = [
            'id',
            'profile_picture',
            'first_name',
            'last_name',
            'user_id',
            'email',
            'phone_number',
            'is_active',
        ]


class AdminUserViewOrdersSerializer(serializers.ModelSerializer):
    print_method = serializers.CharField(source='apparel.printing_method', read_only=True)

    class Meta:
        model = models.Order
        fields = [
            'id',
            'order_id',
            'print_method',
            'quantity',
            'created_at',
            'payment',
            'order_status'
        ]
    
class NotificationsSerializer(serializers.ModelSerializer):
    class Meta:
        model = models.Notifications
        fields = '__all__'
        read_only_fields = ['user', 'created_at']
    
    def create(self, validated_data):
        validated_data['user'] = self.context['request'].user
        return super().create(validated_data)
    

class ListNotificationsSerializer(serializers.ModelSerializer):

    user_profile_picture = serializers.CharField(source='user.profile_picture', read_only=True)
    user_full_name = serializers.CharField(source='user.get_full_name', read_only=True)
    class Meta:
        model = models.Notifications
        fields = [
            'id',
            'user',
            'user_profile_picture',
            'user_full_name',
            'title',
            'message',
            'created_at'
        ]
    
