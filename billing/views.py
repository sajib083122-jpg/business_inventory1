from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.authentication import SessionAuthentication
from rest_framework import status
from django.template.loader import render_to_string
from django.http import HttpResponse
from django.db.models import Count, Sum, F, DecimalField
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
# from accounts.authentication import JWTQueryParamAuthentication
from .models import Invoice
from .serializers import InvoiceSerializer
from inventory.models import Product


# Create your views here.

class CompanyScopedMixin:
    """Shared helper so every view fetches rows scoped to request.user.company.

    Centralizing this avoids repeating the same filter/lookup logic (and the
    risk of forgetting the company filter) in every view.
    """

    def get_company_object(self, queryset, pk):
        return get_object_or_404(queryset, pk=pk, company=self.request.user.company)


class InvoiceListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        invoices = (
            Invoice.objects
            .filter(company=request.user.company)
            .select_related('customer', 'created_by')
            .prefetch_related('items__product')
        )
        return Response(InvoiceSerializer(invoices, many=True).data)

    def post(self, request):
        serializer = InvoiceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(company=request.user.company, created_by=request.user)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class InvoiceDetailView(CompanyScopedMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Invoice.objects.select_related(
            'customer', 'company', 'created_by'
        ).prefetch_related('items__product')

    def get(self, request, pk):
        obj = self.get_company_object(self.get_queryset(), pk)
        return Response(InvoiceSerializer(obj).data)

    def put(self, request, pk):
        obj = self.get_company_object(self.get_queryset(), pk)
        serializer = InvoiceSerializer(obj, data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def patch(self, request, pk):
        obj = self.get_company_object(self.get_queryset(), pk)
        serializer = InvoiceSerializer(obj, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, pk):
        obj = self.get_company_object(self.get_queryset(), pk)
        obj.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class InvoicePrintView(CompanyScopedMixin, APIView):
    """Printable invoice page (no PDF library needed).

    Returns a print-optimised HTML document; the browser turns it into a PDF
    via its own print dialog (Cmd/Ctrl+P -> Save as PDF).

    Because a browser cannot send an Authorization header when the URL is opened
    directly, the access token may be passed as `?token=<access token>`.
    Add `?auto=0` to skip the automatic print dialog.
    """

    # authentication_classes = [JWTQueryParamAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        queryset = Invoice.objects.select_related(
            'customer', 'company', 'created_by'
        ).prefetch_related('items__product')
        invoice = self.get_company_object(queryset, pk)

        html_string = render_to_string('billing/invoice_pdf.html', {
            'invoice': invoice,
            'company': invoice.company,
            'auto_print': request.query_params.get('auto', '1') != '0',
        })

        response = HttpResponse(html_string, content_type='text/html; charset=utf-8')
        response['Content-Disposition'] = f'inline; filename="{invoice.invoice_number}.html"'
        return response


class DashboardSummaryView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        company = request.user.company
        invoices = Invoice.objects.filter(company=company)

        # `total` isn't a real column (it's a property on the model, computed
        # from the invoice's items), so it can't be passed to Sum() directly.
        # Compute the same figure at the DB level from quantity * unit_price
        # across each paid invoice's items instead.
        total_revenue = invoices.filter(status='paid').aggregate(
            total=Coalesce(
                Sum(
                    F('items__quantity') * F('items__unit_price'),
                    output_field=DecimalField(max_digits=10, decimal_places=2),
                ),
                0,
                output_field=DecimalField(max_digits=10, decimal_places=2),
            )
        )['total']

        data = {
            'total_invoices': invoices.count(),
            'total_revenue': total_revenue,
            'invoices_by_status': list(
                invoices.values('status').annotate(count=Count('id'))
            ),
            'low_stock_products': list(
                Product.objects.filter(company=company, stock_quantity__lte=5)
                .values('id', 'name', 'stock_quantity')
            ),
            'top_products': list(
                Product.objects.filter(company=company)
                .order_by('-stock_quantity')
                .values('id', 'name', 'stock_quantity')[:5]
            ),
        }
        return Response(data)


class SalesReportView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        company = request.user.company
        from_date = request.query_params.get('from')
        to_date = request.query_params.get('to')

        qs = (
            Invoice.objects
            .filter(company=company, status='paid')
            .select_related('customer')
            # Same reasoning as DashboardSummaryView: `total` is a model
            # property, not a column, so it's computed per-invoice here
            # from its items instead of being passed straight to .values().
            .annotate(
                total=Coalesce(
                    Sum(
                        F('items__quantity') * F('items__unit_price'),
                        output_field=DecimalField(max_digits=10, decimal_places=2),
                    ),
                    0,
                    output_field=DecimalField(max_digits=10, decimal_places=2),
                )
            )
        )
        if from_date:
            qs = qs.filter(created_at__date__gte=from_date)
        if to_date:
            qs = qs.filter(created_at__date__lte=to_date)

        report = list(
            qs.values(
                'invoice_number',
                'customer__name',
                'created_at',
                'total',
            )
        )
        for row in report:
            row['customer'] = row.pop('customer__name')
            row['date'] = row.pop('created_at')

        return Response({'count': len(report), 'results': report})