from django.db import models
from django.contrib.auth.models import AbstractUser
from .choices import *
from django.utils import timezone
from datetime import timedelta
import random
import string
from django.utils.translation import gettext_lazy as _
from decimal import Decimal



class User(AbstractUser):

    user_id = models.CharField(max_length=10 , unique=True , null=True ,blank=True)

    #register model
    role = models.CharField(choices=UserRoleChoices.choices, max_length=6, default=UserRoleChoices.USER)
    first_name = models.CharField(max_length=50)
    last_name = models.CharField(max_length=50)
    phone_number = models.CharField(max_length=25)
    username = models.CharField(max_length=50, blank=True)
    email = models.EmailField(_('Email'), unique=True, error_messages={'email': 'email must be unique'})
    password = models.CharField(max_length=128)
    consent = models.BooleanField(default=False)
    otp = models.CharField(max_length=6, blank=True, null=True)
    otp_expiry = models.DateTimeField(blank=True, null=True)
     
    #profile model
    profile_picture = models.ImageField(upload_to='user/profile_pictures', blank=True, null=True)
    country = models.CharField(max_length=50, blank=True, null=True)

    #notification settings
    order_confirmation_email = models.BooleanField(default=False, null=True, blank=True)
    payment_success_notification = models.BooleanField(default=False, null=True, blank=True)
    shipping_delivery_updates = models.BooleanField(default=False, null=True, blank=True)
    AI_design_approvals_alerts = models.BooleanField(default=False, null=True, blank=True)
    account_activity_alerts = models.BooleanField(default=False, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username']

    welcome_message = _(
        'Hi, {name}\n'
        'Here is your OTP for registration: {otp}\n'
        'This OTP is valid only for 10 minutes, after that you will need to resent OTP.'
    )

    forget_password_message = _(
        'Hi {name}, you have requested for a password reset for your CAD account.\n'
        'Here is your OTP for password reset: {otp}\n'
        'This OTP is valid only for 10 minutes, after that you will need to resend OTP.'
    )

    def generate_otp(self):
        otp = ''.join(random.choices(string.digits, k=6))
        self.otp = otp
        self.otp_expiry = timezone.now() + timedelta(minutes=10)
        self.save()

    def save(self, *args, **kwargs):
        if not self.user_id:
            last_user = User.objects.order_by('-id').first()  

            if last_user and last_user.user_id:
                try:
                    last_id = int(last_user.user_id.split('-')[1])
                except (IndexError, ValueError):
                    last_id = 100
            else:
                last_id = 100

            new_id = last_id + 1
            self.user_id = f'U-{new_id}'

        super().save(*args, **kwargs)  



    def __str__(self):
        return self.username


class ApparelProductImages(models.Model):
    apparel_product = models.ForeignKey('ApparelProduct', on_delete=models.CASCADE, related_name='product_images')
    image = models.ImageField(upload_to='admin/product/images/')
    
    def __str__(self):
        return f'Image for {self.apparel_product.product_name}'


class ApparelProduct(models.Model):

    product_uid = models.CharField(unique=True, blank=True, null=True)
    product_name = models.CharField(max_length=100, null=True)
    printing_method = models.CharField(choices=ProductPrintMethods.choices, max_length=20, default=ProductPrintMethods.embroidary)
    
    sizes_available = models.ManyToManyField('Size', related_name='apparel_sizes')
    color_options = models.CharField(max_length=100)
    description = models.TextField()
    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)

    
    def save(self, *args, **kwargs):
        if not self.product_uid:
            last_product = ApparelProduct.objects.order_by('-id').first()  

            if last_product and last_product.product_uid:
                try:
                    last_id = int(last_product.product_uid.split('-')[1])
                except (IndexError, ValueError):
                    last_id = 100
            else:
                last_id= 100

            new_id = last_id + 1
            self.product_uid = f'P-{new_id}'

        super().save(*args, **kwargs)  


    def __str__(self):
        return self.product_name


class Size(models.Model):

    name = models.CharField(max_length=20)

    def __str__(self):
        return self.name


class PricingRules(models.Model):

    apparel_product = models.OneToOneField(ApparelProduct, on_delete=models.CASCADE, related_name='pricing_rule')
    base_price = models.DecimalField(max_digits=6, decimal_places=2)

    logo_design_cost = models.DecimalField(max_digits=6, decimal_places=2, default=10.00)

    class Meta:
        verbose_name = 'Pricing Rule'
        verbose_name_plural = 'Pricing Rules'

    def __str__(self):
        return f'{self.apparel_product.product_name} - {self.base_price}'
    

class UserDesignCanvasImages(models.Model):
    user_design = models.ForeignKey('UserDesign', on_delete=models.CASCADE, related_name='canvas_images')
    image = models.ImageField(upload_to='user/product-design/canvas_images/')
    
    def __str__(self):
        return f'Canvas Image for Design {self.user_design.id}'



class UserDesign(models.Model):

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='designs')

    #upload your art work
    apparel = models.ForeignKey(ApparelProduct, on_delete=models.CASCADE, related_name='user_designs')
    design_category = models.CharField(max_length=20, choices=UserDesignCategory.choices, default=UserDesignCategory.CUSTOM_DESIGN)
    design_type = models.CharField(max_length=20, choices=UserDesignType.choices, default=UserDesignType.LOGO_DESIGN)

    prompt = models.TextField(blank=True, null=True)

    style = models.CharField(max_length=20, choices=ProductPrintMethods.choices, default=ProductPrintMethods.embroidary)
    shirt_size = models.ForeignKey(Size, on_delete=models.CASCADE, related_name='user_design_size')
    color = models.CharField(max_length=30, default='black')
    logo_quantity = models.IntegerField(default=1)

    created_at = models.DateTimeField(auto_now_add=True)
    is_draft = models.BooleanField(default=False)

    @property
    def design_cost(self):
        
        if not hasattr(self.apparel, 'pricing_rule') or not self.apparel.pricing_rule:
            raise ValueError(f"PricingRule not found for product ID {self.apparel.id}")

        pricing_rule = self.apparel.pricing_rule
        cost = pricing_rule.base_price
        
        if self.design_type == 'logo_design':
            cost += pricing_rule.logo_design_cost * self.logo_quantity
        
        return cost

    def __str__(self):
        return f'Product {self.id} - User: {self.user.id}'



class ShippingAddress(models.Model):

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='shipping_address')

    full_name = models.CharField(max_length=69)
    phone_number = models.CharField(max_length=15)
    email = models.EmailField(unique=True)
    street_address = models.TextField()
    city = models.CharField(max_length=128)
    postal_code = models.CharField(max_length=10)
    province_state = models.CharField(max_length=69)  
    country = models.CharField(max_length=50)


    class Meta:
        verbose_name = 'Shipping Address'
        verbose_name_plural = 'Shipping Addresses'

    
    def __str__(self):
        return f'User {self.user.get_full_name()} Shipping Address'




class BillingAddress(models.Model):

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='billing_address')

    full_name = models.CharField(max_length=69)
    phone_number = models.CharField(max_length=15)
    email = models.EmailField(unique=True)
    street_address = models.TextField()
    city = models.CharField(max_length=128)
    postal_code = models.CharField(max_length=10)
    province_state = models.CharField(max_length=69)  
    country = models.CharField(max_length=50)



    class Meta:
        verbose_name = 'Billing Address'
        verbose_name_plural = 'Billing Addresses'


    def __str__(self):
        return f'User {self.user.get_full_name()} Billing Address'


def get_estimated_delivery_date():
    return timezone.now() + timedelta(days=5)

class Order(models.Model):

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='user_orders')
    user_design = models.ForeignKey(UserDesign, on_delete=models.CASCADE, related_name='design_orders')
    shipping_address = models.ForeignKey(ShippingAddress, on_delete=models.SET_NULL, null=True, related_name='shipping_orders')

    order_id = models.CharField(max_length=10, unique=True)

    design_type = models.CharField(max_length=20)
    apparel = models.ForeignKey(ApparelProduct, on_delete=models.SET_NULL, null=True)
    color = models.CharField(max_length=20) 
    print_method = models.CharField(max_length=20) 
    quantity = models.IntegerField(default=1)
    date = models.DateField(auto_now_add=True)
    payment = models.CharField(max_length=10, choices=PaymentStatus.choices, default=PaymentStatus.UNPAID)

    order_status = models.CharField(max_length=20, choices=OrderStatus.choices, default=OrderStatus.PROCESSING)
    order_tracking_status = models.CharField(max_length=20, choices=OrderTrackingStatus.choices, default=OrderTrackingStatus.ORDER_PLACED)

    subtotal = models.DecimalField(max_digits=10, decimal_places=2)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    estimated_delivery_date = models.DateTimeField(default=get_estimated_delivery_date)

    def calculate_price(self):
        try:
            pricing_rule = self.apparel.pricing_rule
            base_price = pricing_rule.base_price if pricing_rule.base_price else 0
        except PricingRules.DoesNotExist:
            base_price = Decimal('0.00')

        logo_design_cost = pricing_rule.logo_design_cost if self.design_type == 'logo_design' and pricing_rule is not None  else 0

        if self.quantity in range(11, 21):
            quantity_discount = Decimal('0.90')  # 10% discount
        elif self.quantity in range(21, 31):
                quantity_discount = Decimal('0.80')  # 20% discount
        elif self.quantity > 30:
            quantity_discount = Decimal('0.70')  # 30% discount
        else:
            quantity_discount = Decimal('1.00')  # No discount
        
        item_price = (base_price * quantity_discount) * self.quantity
        logo_cost = logo_design_cost * self.user_design.logo_quantity

        self.subtotal = item_price + logo_cost

        return self.subtotal

    def save(self, *args, **kwargs):

        if not self.order_id:
            last_order = Order.objects.order_by('id').last()
            if last_order and last_order.order_id:
                try:
                    last_id = int(last_order.order_id.split('-')[1])
                except:
                    last_id = 100
            else:
                last_id = 100
            new_id = last_id + 1
            self.order_id = f'A-{new_id}'


        if self.order_tracking_status == 'delivered':
            self.order_status = OrderStatus.COMPLETED
        elif self.order_status != OrderStatus.CANCELLED:
            self.order_status = OrderStatus.PROCESSING
        self.calculate_price()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Order #{self.pk} - {self.order_status}"

class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    size = models.ForeignKey(Size, on_delete=models.SET_NULL, null=True)
    quantity = models.IntegerField()

    def __str__(self):
        return f'{self.size.name} x {self.quantity}'

class Notifications(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    title = models.CharField(max_length=100)
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)