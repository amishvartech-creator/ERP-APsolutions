from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Optional
from pydantic import BaseModel


DashboardRangePreset = Literal[
    "today",
    "yesterday",
    "this_week",
    "this_month",
    "last_month",
    "this_year",
    "custom",
]


class DashboardKpis(BaseModel):
    total_sales: Decimal
    total_purchases: Decimal
    total_revenue: Decimal
    total_expenses: Decimal
    net_profit: Decimal
    outstanding_payments: Decimal
    outstanding_receivables: Decimal
    total_customers: int
    total_suppliers: int
    total_employees: int
    total_products: int
    low_stock_products: int


class MonthlySeriesPoint(BaseModel):
    month: str
    sales: Decimal
    purchases: Decimal
    revenue: Decimal
    expenses: Decimal
    net_profit: Decimal


class ExpenseCategoryBreakdown(BaseModel):
    category: str
    amount: Decimal


class DepartmentPerformancePoint(BaseModel):
    department: str
    employees: int
    expenses: Decimal
    payroll: Decimal


class TopSellingProductPoint(BaseModel):
    product_id: int
    product_name: str
    sku: str
    quantity_sold: Decimal
    revenue: Decimal


class RecentTransactionItem(BaseModel):
    id: str
    tx_type: str
    reference: str
    party: str
    tx_date: date
    amount: Decimal
    status: str


class RecentActivityItem(BaseModel):
    id: int
    action: str
    module: str
    actor_name: str
    created_at: datetime


class DashboardResponse(BaseModel):
    filter_preset: DashboardRangePreset
    start_date: date
    end_date: date
    kpis: DashboardKpis
    monthly_series: list[MonthlySeriesPoint]
    expense_analysis: list[ExpenseCategoryBreakdown]
    department_performance: list[DepartmentPerformancePoint]
    top_selling_products: list[TopSellingProductPoint]
    recent_transactions: list[RecentTransactionItem]
    recent_activities: list[RecentActivityItem]
