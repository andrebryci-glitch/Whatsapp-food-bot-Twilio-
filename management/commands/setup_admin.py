# core/management/commands/setup_admin.py
from django.core.management.base import BaseCommand
from core.models import Customer

class Command(BaseCommand):
    help = 'Makes a phone number an admin'
    
    def add_arguments(self, parser):
        parser.add_argument('phone_number', type=str)
    
    def handle(self, *args, **options):
        phone = options['phone_number']
        
        # Format: ensure it starts with +
        if not phone.startswith('+'):
            phone = '+' + phone
        
        customer, created = Customer.objects.get_or_create(
            phone_number=phone,
            defaults={'name': 'Admin', 'is_admin': True}
        )
        
        if not created:
            customer.is_admin = True
            customer.save()
        
        self.stdout.write(f"✓ Admin set: {phone}")