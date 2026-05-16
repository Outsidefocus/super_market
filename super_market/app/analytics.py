# app/analytics.py
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
import pandas as pd


from app.database import get_db
from app import models, schemas
from app.auth import get_current_active_user

router = APIRouter()


@router.get("/sales-trends/")
async def get_sales_trends(
    period: str = "daily",  # daily, weekly, monthly
    days: int = 30,
    db: Session = Depends(get_db),
    current_user: schemas.User = Depends(get_current_active_user)
):
  """Get sales trends over time"""
  if current_user.role not in ["admin", "manager"]:
    raise HTTPException(status_code=403, detail="Insufficient permissions")

  end_date = datetime.utcnow()
  start_date = end_date - timedelta(days=days)

  # Query sales data
  sales = db.query(models.Sale).filter(
    models.Sale.created_at >= start_date,
    models.Sale.created_at <= end_date
  ).all()

  if not sales:
    return {"message": "No sales data found"}

  # Convert to DataFrame for analysis
  sales_data = []
  for sale in sales:
    sales_data.append({
      "date": sale.created_at.date(),
      "amount": sale.final_amount,
      "transaction_id": sale.transaction_id,
      "cashier_id": sale.cashier_id
    })

  df = pd.DataFrame(sales_data)

  # Group by period
  if period == "daily":
    df['period'] = df['date'].astype(str)
    group_col = 'date'
  elif period == "weekly":
    df['period'] = df['date'].apply(lambda x: f"{x.isocalendar().year}-W{x.isocalendar().week}")
    group_col = 'period'
  else:  # monthly
    df['period'] = df['date'].apply(lambda x: x.strftime("%Y-%m"))
    group_col = 'period'

  # Calculate metrics
  trends = df.groupby(group_col).agg({
    'amount': ['sum', 'count', 'mean'],
    'transaction_id': 'nunique'
  }).reset_index()

  trends.columns = ['period', 'total_sales', 'transaction_count', 'average_transaction', 'unique_transactions']

  # Calculate growth
  trends['sales_growth'] = trends['total_sales'].pct_change() * 100
  trends['transaction_growth'] = trends['transaction_count'].pct_change() * 100

  return trends.to_dict(orient='records')


@router.get("/profit-analysis/")
async def get_profit_analysis(
    days: int = 30,
    by_category: bool = False,
    db: Session = Depends(get_db),
    current_user: schemas.User = Depends(get_current_active_user)
):
  """Analyze profit by product/category"""
  if current_user.role not in ["admin", "manager"]:
    raise HTTPException(status_code=403, detail="Insufficient permissions")

  end_date = datetime.utcnow()
  start_date = end_date - timedelta(days=days)

  # Query sale items with profit data
  sale_items = db.query(
    models.SaleItem,
    models.Product
  ).join(
    models.Product, models.Product.id == models.SaleItem.product_id
  ).join(
    models.Sale, models.SaleItem.sale_id == models.Sale.id
  ).filter(
    models.Sale.created_at >= start_date,
    models.Sale.created_at <= end_date
  ).all()

  if not sale_items:
    return {"message": "No profit data found"}

  # Aggregate data
  profit_data = {}

  for item, product in sale_items:
    key = product.category if by_category else product.name

    if key not in profit_data:
      profit_data[key] = {
        "total_sales": 0,
        "total_quantity": 0,
        "total_profit": 0,
        "average_profit_margin": 0,
        "products": [] if by_category else None
      }

    profit_data[key]["total_sales"] += item.total_price
    profit_data[key]["total_quantity"] += item.quantity
    profit_data[key]["total_profit"] += item.profit

    # Calculate profit margin for this item
    if item.unit_price > 0:
      cost_price = product.cost_price
      item_margin = ((item.unit_price - cost_price) / cost_price * 100) if cost_price > 0 else 0
      profit_data[key]["average_profit_margin"] = (
                                                      profit_data[key]["average_profit_margin"] + item_margin
                                                  ) / 2

    if by_category and product.name not in profit_data[key]["products"]:
      profit_data[key]["products"].append(product.name)

  # Convert to list
  result = []
  for key, data in profit_data.items():
    result.append({
      "category" if by_category else "product": key,
      **data
    })

  # Sort by total profit
  result.sort(key=lambda x: x["total_profit"], reverse=True)

  return result


@router.get("/customer-analytics/")
async def get_customer_analytics(
    segment_by: str = "spending",  # spending, frequency, recency
    top_n: int = 10,
    db: Session = Depends(get_db),
    current_user: schemas.User = Depends(get_current_active_user)
):
  """Analyze customer behavior"""
  if current_user.role not in ["admin", "manager"]:
    raise HTTPException(status_code=403, detail="Insufficient permissions")

  customers = db.query(models.Customer).all()

  if not customers:
    return {"message": "No customer data found"}

  # Prepare customer data
  customer_data = []
  for customer in customers:
    # Calculate days since last visit
    days_since_last = (
      (datetime.utcnow() - customer.last_visit).days
      if customer.last_visit else 999
    )

    # Calculate visit frequency (visits per month)
    months_since_creation = max(1, (datetime.utcnow() - customer.created_at).days / 30)
    visit_frequency = customer.visit_count / months_since_creation

    customer_data.append({
      "customer_id": customer.id,
      "customer_name": customer.name,
      "total_spent": customer.total_spent,
      "visit_count": customer.visit_count,
      "average_transaction": customer.average_transaction,
      "days_since_last_visit": days_since_last,
      "visit_frequency": visit_frequency,
      "customer_segment": customer.customer_segment or "unknown"
    })

  df = pd.DataFrame(customer_data)

  # Segment customers
  if segment_by == "spending":
    df = df.sort_values("total_spent", ascending=False)
    segment_col = "total_spent"
  elif segment_by == "frequency":
    df = df.sort_values("visit_frequency", ascending=False)
    segment_col = "visit_frequency"
  else:  # recency
    df = df.sort_values("days_since_last_visit", ascending=True)
    segment_col = "days_since_last_visit"

  # Get top customers
  top_customers = df.head(top_n).to_dict(orient='records')

  # Calculate overall metrics
  total_customers = len(df)
  total_revenue = df["total_spent"].sum()
  avg_spending = df["total_spent"].mean()
  avg_frequency = df["visit_frequency"].mean()

  # Calculate churn risk
  churn_risk_customers = len(df[df["days_since_last_visit"] > 60])
  churn_rate = churn_risk_customers / total_customers if total_customers > 0 else 0

  return {
    "total_customers": total_customers,
    "total_revenue": total_revenue,
    "average_spending": avg_spending,
    "average_visit_frequency": avg_frequency,
    "churn_rate_percent": churn_rate * 100,
    "top_customers": top_customers,
    "segment_metric": segment_by
  }


@router.get("/inventory-turnover/")
async def get_inventory_turnover(
    days: int = 90,
    db: Session = Depends(get_db),
    current_user: schemas.User = Depends(get_current_active_user)
):
  """Calculate inventory turnover ratio"""
  if current_user.role not in ["admin", "manager"]:
    raise HTTPException(status_code=403, detail="Insufficient permissions")

  # Get sales data
  end_date = datetime.utcnow()
  start_date = end_date - timedelta(days=days)

  # Calculate Cost of Goods Sold (COGS)
  sale_items = db.query(models.SaleItem).join(
    models.Sale
  ).join(
    models.Product
  ).filter(
    models.Sale.created_at >= start_date,
    models.Sale.created_at <= end_date
  ).all()

  cogs = sum(item.quantity * item.product.cost_price for item in sale_items)

  # Calculate average inventory value
  products = db.query(models.Product).all()
  avg_inventory_value = sum(
    (product.current_stock + product.min_stock) / 2 * product.cost_price
    for product in products
  )

  # Calculate turnover ratio
  turnover_ratio = cogs / avg_inventory_value if avg_inventory_value > 0 else 0

  # Calculate days in inventory
  days_in_inventory = days / turnover_ratio if turnover_ratio > 0 else 999

  # Identify slow-moving items
  slow_moving = []
  for product in products:
    # Calculate product turnover
    product_sales = sum(
      item.quantity for item in sale_items
      if item.product_id == product.id
    )
    avg_product_stock = (product.current_stock + product.min_stock) / 2
    product_turnover = product_sales / avg_product_stock if avg_product_stock > 0 else 0

    if product_turnover < 0.5:  # Less than 0.5 turns in the period
      slow_moving.append({
        "product_id": product.id,
        "product_name": product.name,
        "category": product.category,
        "current_stock": product.current_stock,
        "sales_quantity": product_sales,
        "turnover_ratio": product_turnover
      })

  return {
    "period_days": days,
    "cost_of_goods_sold": cogs,
    "average_inventory_value": avg_inventory_value,
    "turnover_ratio": turnover_ratio,
    "days_in_inventory": days_in_inventory,
    "interpretation": "Higher ratio indicates faster selling" if turnover_ratio > 2 else "Consider optimizing inventory",
    "slow_moving_items": slow_moving[:10]  # Top 10 slow movers
  }


@router.get("/real-time-metrics/")
async def get_real_time_metrics(
    db: Session = Depends(get_db),
    current_user: schemas.User = Depends(get_current_active_user)
):
  """Get real-time dashboard metrics"""
  if current_user.role not in ["admin", "manager"]:
    raise HTTPException(status_code=403, detail="Insufficient permissions")

  now = datetime.utcnow()
  today_start = datetime(now.year, now.month, now.day)

  # Today's sales
  today_sales = db.query(models.Sale).filter(
    models.Sale.created_at >= today_start
  ).all()

  # Low stock alerts
  low_stock = db.query(models.Product).filter(
    not models.Product.min_stock < models.Product.current_stock
  ).count()

  # Recent transactions
  recent_transactions = db.query(models.Sale).order_by(
    models.Sale.created_at.desc()
  ).limit(10).all()

  # Active customers today
  today_customers = len(set(sale.customer_id for sale in today_sales if sale.customer_id))

  # Calculate metrics
  metrics = {
    "today": {
      "revenue": sum(sale.final_amount for sale in today_sales),
      "transactions": len(today_sales),
      "customers": today_customers,
      "average_basket": sum(sale.final_amount for sale in today_sales) / len(today_sales) if today_sales else 0
    },
    "alerts": {
      "low_stock": low_stock,
      "pending_orders": 0,  # Could be extended
      "system_alerts": 0
    },
    "inventory": {
      "total_products": db.query(models.Product).count(),
      "out_of_stock": db.query(models.Product).filter(0 == models.Product.current_stock).count(),
      "need_restock": low_stock
    },
    "performance": {
      "conversion_rate": (today_customers / max(1, today_customers + 10)) * 100,  # Simplified
      "hourly_revenue": sum(sale.final_amount for sale in today_sales) / max(1, now.hour + 1)
    }
  }

  # Recent transactions summary
  recent_summary = []
  for sale in recent_transactions:
    cashier = db.query(models.User).filter(sale.cashier_id == models.User.id).first()
    recent_summary.append({
      "time": sale.created_at.strftime("%H:%M"),
      "amount": sale.final_amount,
      "transaction_id": sale.transaction_id,
      "cashier": cashier.username if cashier else "Unknown",
      "payment_method": sale.payment_method
    })

  metrics["recent_transactions"] = recent_summary

  return metrics