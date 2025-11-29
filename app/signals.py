from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.dispatch import receiver
from .utils import send_login_email, send_logout_email


@receiver(user_logged_in)
def handle_user_logged_in(sender, request, user, **kwargs):
    if user.order_confirmation_email:
        send_login_email.delay(user.email)
    else:
        pass


@receiver(user_logged_out)
def handle_user_logged_out(sender, request, user, **kwargs):
    if user.order_confirmation_email:
        send_logout_email.delay(user)
    else:
        pass