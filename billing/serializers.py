from rest_framework import serializers
from django.db import transaction
from django.db.models import F

from billing.models import Invoice, InvoiceItem


class InvoiceItemSerializer(serializers.ModelSerializer):
    subtotal = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    product_name = serializers.CharField(source='product.name', read_only=True)

    class Meta:
        model = InvoiceItem
        fields = ['id', 'product', 'product_name', 'quantity', 'unit_price', 'subtotal']
        read_only_fields = ['product_name', 'subtotal']

    def validate_quantity(self, value):
        if value <= 0:
            raise serializers.ValidationError('Quantity must be greater than zero.')
        return value


class InvoiceSerializer(serializers.ModelSerializer):
    items = InvoiceItemSerializer(many=True)
    total_amount = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    customer_name = serializers.CharField(source='customer.name', read_only=True)

    class Meta:
        model = Invoice
        fields = [
            'id', 'company', 'customer', 'customer_name', 'created_by',
            'invoice_number', 'status', 'created_at', 'total_amount', 'items',
        ]
        read_only_fields = ['company', 'total_amount', 'customer_name']

    # ---- stock helpers -------------------------------------------------

    def _decrement_stock(self, items_data):
        """Reduce stock for each item's product, atomically at the DB level.

        Uses F() so two requests decrementing the same product concurrently
        can't read the same stale stock_quantity and overwrite each other's
        update (the lost-update race the original .save() version had).
        """
        for item in items_data:
            product = item['product']
            updated = (
                type(product).objects
                .filter(pk=product.pk, stock_quantity__gte=item['quantity'])
                .update(stock_quantity=F('stock_quantity') - item['quantity'])
            )
            if not updated:
                raise serializers.ValidationError(
                    f"Not enough stock for '{product.name}'."
                )

    def _restore_stock(self, items):
        """Reverse of _decrement_stock, used when items are replaced/removed."""
        for item in items:
            type(item.product).objects.filter(pk=item.product_id).update(
                stock_quantity=F('stock_quantity') + item.quantity
            )

    # ---- create / update -------------------------------------------------

    def create(self, validated_data):
        items_data = validated_data.pop('items')

        with transaction.atomic():
            invoice = Invoice.objects.create(**validated_data)
            # One round-trip for all items instead of one INSERT per item.
            InvoiceItem.objects.bulk_create(
                [InvoiceItem(invoice=invoice, **item) for item in items_data]
            )
            self._decrement_stock(items_data)
        return invoice

    def update(self, instance, validated_data):
        items_data = validated_data.pop('items', None)

        for attr, value in validated_data.items():
            setattr(instance, attr, value)

        with transaction.atomic():
            instance.save()

            if items_data is not None:
                existing_items = list(instance.items.select_related('product').all())
                self._restore_stock(existing_items)     # give back stock for the old lines
                instance.items.all().delete()

                InvoiceItem.objects.bulk_create(
                    [InvoiceItem(invoice=instance, **item) for item in items_data]
                )
                self._decrement_stock(items_data)        # take stock for the new lines

        return instance