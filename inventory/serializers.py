from rest_framework import serializers
from inventory.models import Customer, Category, Product


class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = ['id', 'name', 'email', 'phone_number', 'address', 'company', 'created_at', 'updated_at']
        read_only_fields = ['company']


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ['id', 'name', 'description', 'company', 'parent', 'created_at', 'updated_at']
        read_only_fields = ['company'] 


class ProductSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source='category.name', read_only=True)

    class Meta:
        model = Product
        fields = ['id', 'company', 'category', 'category_name', 'name', 'sku', 'description',
                   'price', 'stock_quantity', 'created_at', 'updated_at']
        read_only_fields = ['company']        


