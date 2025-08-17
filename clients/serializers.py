from rest_framework import serializers
from .models import (
    Transaction, Stock, SaleHistory, SaleItem,
    Category, StockMovement, ReturnItem, CashSession
)
from rest_framework.validators import UniqueValidator

# ---------- базовые ----------------------------------------------------------

class TransactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Transaction
        fields = '__all__'


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ['id', 'name']


class StockSerializer(serializers.ModelSerializer):
    category = CategorySerializer(read_only=True)

    class Meta:
        model = Stock
        fields = '__all__'


# ---------- STOCK create (поддержка: один объект ИЛИ массив объектов) -------

class StockBulkWrapperSerializer(serializers.ListSerializer):
    """
    ListSerializer, который поддерживает child.create(), возвращающий
    либо один объект, либо список объектов, и 'сплющивает' их в один список.
    """
    def create(self, validated_data):
        result = []
        for entry in validated_data:
            created = self.child.create(entry)
            if isinstance(created, list):
                result.extend(created)
            else:
                result.append(created)
        return result


class StockCreateSerializer(serializers.Serializer):
    """
    ВХОД:
      {
        "name": "...",
        "code": ["A1","A2"],   # ← массив строк
        "price": "...",
        "price_seller": "...",
        "quantity": "...",
        "unit": "шт",
        "category_id": 1       # опционально
      }

    ПОВЕДЕНИЕ:
      На каждый код из code создаётся ОТДЕЛЬНЫЙ Stock с одинаковыми прочими полями.
    """
    code = serializers.ListField(
        child=serializers.CharField(max_length=50),
        write_only=True
    )
    name = serializers.CharField()
    price = serializers.DecimalField(max_digits=10, decimal_places=2)
    price_seller = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, allow_null=True)
    quantity = serializers.DecimalField(max_digits=10, decimal_places=2)
    unit = serializers.CharField()
    category_id = serializers.PrimaryKeyRelatedField(
        queryset=Category.objects.all(),
        source='category',
        write_only=True,
        required=False,
        allow_null=True,
    )

    class Meta:
        # КЛЮЧЕВОЕ: говорим DRF использовать наш обёрточный ListSerializer
        list_serializer_class = StockBulkWrapperSerializer

    def create(self, validated_data):
        codes = validated_data.pop("code")
        created = []
        for code in codes:
            obj = Stock.objects.create(
                code=code,
                fixed_quantity=validated_data.get("quantity"),
                **validated_data
            )
            created.append(obj)
        # Возвращаем список — ListSerializer умеет это "сплющить"
        return created


# ---------- продажи ----------------------------------------------------------

class SaleItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = SaleItem
        fields = ['id', 'code', 'name', 'price', 'quantity', 'total']


class SaleHistorySerializer(serializers.ModelSerializer):
    items = SaleItemSerializer(many=True)

    class Meta:
        model = SaleHistory
        fields = ['id', 'payment_type', 'total', 'date', 'items']

    def create(self, validated_data):
        """
        - создаём продажу и позиции
        - уменьшаем Stock.quantity
        - пишем StockMovement
        """
        from .models import StockMovement, Stock

        items_data = validated_data.pop('items')
        sale = SaleHistory.objects.create(**validated_data)

        for item_data in items_data:
            SaleItem.objects.create(sale=sale, **item_data)

            stock_obj = Stock.objects.get(code=item_data['code'])
            stock_obj.quantity -= item_data['quantity']
            stock_obj.save()

            StockMovement.objects.create(
                stock=stock_obj,
                movement_type='sale',
                quantity=item_data['quantity'],
                sale=sale,
                comment='Продажа'
            )

        return sale


# ---------- движение по складу ----------------------------------------------

class StockMovementSerializer(serializers.ModelSerializer):
    stock_name = serializers.CharField(source='stock.name', read_only=True)

    class Meta:
        model = StockMovement
        fields = ['id', 'stock', 'stock_name', 'movement_type',
                  'quantity', 'comment', 'date', 'sale']


# ---------- возврат ----------------------------------------------------------

class ReturnItemSerializer(serializers.ModelSerializer):
    class Meta:
        model  = ReturnItem
        fields = ["id", "sale_item", "quantity", "reason", "date"]


class CashSessionSerializer(serializers.ModelSerializer):
    class Meta:
        model  = CashSession
        fields = ['id', 'opened_at', 'opening_sum', 'closed_at', 'closing_sum', 'is_open']
        read_only_fields = ['opened_at', 'closed_at', 'is_open']