from django.contrib import admin
from app import models
# Register your models here.


admin.site.register(
    [
        models.User,
        models.UserDesign,
        models.Size,
        models.ShippingAddress,
        models.BillingAddress,
        models.Order,
        models.Notifications,
    ]
)

@admin.register(models.ApparelProduct)
class ApparelProductAdmin(admin.ModelAdmin):
    list_display = ('id', 'product_name')

@admin.register(models.PricingRules)
class PricingRuleAdmin(admin.ModelAdmin):
    list_display = ('id', 'apparel_product', 'base_price', 'logo_design_cost')