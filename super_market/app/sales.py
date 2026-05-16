# app/sales.py
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from datetime import datetime
import random
import string
from typing import List

from app.database import get_db
from app import models, schemas
from app.auth import get_current_active_user
from app.ai_agent import fraud_detector

router = APIRouter()


def generate_transaction_id():
  """Generate unique transaction ID"""
  timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
  random_str = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
  return f"TXN-{timestamp}-{random_str}"


@router.post("/checkout/", response_model=schemas.Sale)
async def checkout(
    sale_data: schemas.SaleCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: schemas.User = Depends(get_current_active_user)
):
  """Process a sale/checkout"""
  if current_user.role not in ["admin", "manager", "cashier"]:
    raise HTTPException(status_code=403, detail="Insufficient permissions")

  try:
    # Generate transaction ID
    transaction_id = generate_transaction_id()

    # Calculate totals
    total_amount = 0
    tax_rate = 0.08  # 8% tax
    items_data = []

    # Process each item
    for item in sale_data.items:
      # Get product
      product = db.query(models.Product).filter(models.Product.id == item.product_id).first()
      if not product:
        raise HTTPException(status_code=404, detail=f"Product {item.product_id} not found")

      # Check stock
      if product.current_stock < item.quantity:
        raise HTTPException(
          status_code=400,
          detail=f"Insufficient stock for {product.name}. Available: {product.current_stock}"
        )

      # Use provided price or product selling price
      unit_price = item.unit_price if item.unit_price else product.selling_price
      item_total = unit_price * item.quantity
      item_profit = (unit_price - product.cost_price) * item.quantity

      total_amount += item_total

      # Store item data
      items_data.append({
        "product": product,
        "quantity": item.quantity,
        "unit_price": unit_price,
        "total_price": item_total,
        "profit": item_profit
      })

    # Calculate tax and final amount
    tax_amount = total_amount * tax_rate
    final_amount = total_amount + tax_amount

    # Create sale record
    sale = models.Sale(
      transaction_id=transaction_id,
      cashier_id=current_user.id,
      customer_id=sale_data.customer_id,
      total_amount=total_amount,
      tax_amount=tax_amount,
      final_amount=final_amount,
      payment_method=sale_data.payment_method,
      payment_status="completed"
    )

    db.add(sale)
    db.flush()  # Get sale ID

    # Create sale items and update stock
    for item_data in items_data:
      # Create sale item
      sale_item = models.SaleItem(
        sale_id=sale.id,
        product_id=item_data["product"].id,
        quantity=item_data["quantity"],
        unit_price=item_data["unit_price"],
        total_price=item_data["total_price"],
        profit=item_data["profit"]
      )
      db.add(sale_item)

      # Update product stock
      item_data["product"].current_stock -= item_data["quantity"]

      # Log inventory change
      log = models.InventoryLog(
        product_id=item_data["product"].id,
        change_type="sale",
        quantity_change=-item_data["quantity"],
        previous_stock=item_data["product"].current_stock + item_data["quantity"],
        new_stock=item_data["product"].current_stock,
        reason="Sale",
        user_id=current_user.id
      )
      db.add(log)

    # Update customer stats if customer exists
    if sale_data.customer_id:
      customer = db.query(models.Customer).filter(sale_data.customer_id == models.Customer.id).first()
      if customer:
        customer.total_spent += final_amount
        customer.visit_count += 1
        customer.average_transaction = customer.total_spent / customer.visit_count
        customer.last_visit = datetime.utcnow()

    # AI Fraud Detection (background task)
    background_tasks.add_task(check_fraud_pattern, sale, items_data, db)

    db.commit()
    db.refresh(sale)

    return sale

  except Exception as e:
    db.rollback()
    raise HTTPException(status_code=500, detail=f"Checkout failed: {str(e)}")


async def check_fraud_pattern(sale: models.Sale, items_data: List, db: Session):
  """Background task for fraud detection"""
  try:
    # Prepare transaction data for fraud detection
    transaction_data = {
      "transaction_id": sale.transaction_id,
      "amount": sale.final_amount,
      "item_count": len(items_data),
      "hour": sale.created_at.hour,
      "cashier_id": sale.cashier_id,
      "payment_method": sale.payment_method,
      "items": [{
        "product_id": item_data["product"].id,
        "quantity": item_data["quantity"],
        "price": item_data["unit_price"]
      } for item_data in items_data]
    }

    # Get fraud score
    if fraud_detector:
      fraud_score = fraud_detector.analyze_transaction(transaction_data)

      # Update sale with fraud score
      sale.fraud_score = fraud_score
      sale.unusual_pattern = fraud_score > 0.7

      db.commit()

  except Exception as e:
    print(f"Fraud detection error: {e}")


@router.get("/sales/", response_model=List[schemas.Sale])
async def get_sales(
    skip: int = 0,
    limit: int = 100,
    start_date: datetime = None,
    end_date: datetime = None,
    cashier_id: int = None,
    db: Session = Depends(get_db),
    current_user: schemas.User = Depends(get_current_active_user)
):
  """Get sales records with filters"""
  if current_user.role not in ["admin", "manager"]:
    raise HTTPException(status_code=403, detail="Insufficient permissions")

  query = db.query(models.Sale)

  if start_date:
    query = query.filter(models.Sale.created_at >= start_date)
  if end_date:
    query = query.filter(models.Sale.created_at <= end_date)
  if cashier_id:
    query = query.filter(cashier_id == models.Sale.cashier_id)

  sales = query.order_by(models.Sale.created_at.desc()).offset(skip).limit(limit).all()
  return sales


@router.get("/daily-report/")
async def get_daily_report(
    date: datetime = None,
    db: Session = Depends(get_db),
    current_user: schemas.User = Depends(get_current_active_user)
):
  """Get daily sales report"""
  if current_user.role not in ["admin", "manager"]:
    raise HTTPException(status_code=403, detail="Insufficient permissions")

  if not date:
    date = datetime.utcnow().date()

  # Get sales for the day
  start_datetime = datetime.combine(date, datetime.min.time())
  end_datetime = datetime.combine(date, datetime.max.time())

  sales = db.query(models.Sale).filter(
    models.Sale.created_at >= start_datetime,
    models.Sale.created_at <= end_datetime
  ).all()

  # Calculate metrics
  total_sales = len(sales)
  total_revenue = sum(sale.final_amount for sale in sales)
  total_profit = sum(
    sum(item.profit for item in sale.items)
    for sale in sales if sale.items
  )

  # Get top products
  sale_items = db.query(models.SaleItem).join(models.Sale).filter(
    models.Sale.created_at >= start_datetime,
    models.Sale.created_at <= end_datetime
  ).all()

  product_sales = {}
  for item in sale_items:
    product_sales[item.product.name] = product_sales.get(item.product.name, 0) + item.quantity

  top_products = sorted(product_sales.items(), key=lambda x: x[1], reverse=True)[:10]

  return {
    "date": date.isoformat(),
    "total_transactions": total_sales,
    "total_revenue": total_revenue,
    "total_profit": total_profit,
    "average_transaction": total_revenue / total_sales if total_sales > 0 else 0,
    "top_products": [{"product": name, "quantity": qty} for name, qty in top_products]
  }