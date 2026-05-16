# app/inventory.py
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from datetime import datetime
from typing import List, Optional

from app.database import get_db
from app import models, schemas
from app.auth import get_current_active_user

router = APIRouter()


@router.post("/products/", response_model=schemas.Product)
async def create_product(
    product: schemas.ProductCreate,
    db: Session = Depends(get_db),
    current_user: schemas.User = Depends(get_current_active_user)
):
  """Add new product to inventory"""
  if current_user.role not in ["admin", "manager", "stocker"]:
    raise HTTPException(status_code=403, detail="Insufficient permissions")

  # Check if product with barcode already exists
  existing = db.query(models.Product).filter(
    product.barcode == models.Product.barcotde
  ).first()
  if existing:
    raise HTTPException(status_code=400, detail="Product with this barcode already exists")

  # Calculate margin
  if product.selling_price > 0 and product.cost_price > 0:
    margin = ((product.selling_price - product.cost_price) / product.cost_price) * 100
  else:
    margin = 0

  # Create product
  db_product = models.Product(
    **product.dict(),
    margin_percentage=margin,
    demand_score=0,
    price_sensitivity=0,
    seasonal_factor=1.0
  )

  db.add(db_product)
  db.commit()
  db.refresh(db_product)

  # Log inventory change
  log = models.InventoryLog(
    product_id=db_product.id,
    change_type="restock",
    quantity_change=product.current_stock,
    previous_stock=0,
    new_stock=product.current_stock,
    reason="Initial stock",
    user_id=current_user.id
  )
  db.add(log)
  db.commit()

  return db_product


@router.get("/products/", response_model=List[schemas.Product])
async def get_products(
    skip: int = 0,
    limit: int = 100,
    category: Optional[str] = None,
    low_stock: bool = False,
    db: Session = Depends(get_db),
    current_user: schemas.User = Depends(get_current_active_user)
):
  """Get products with optional filters"""
  query = db.query(models.Product)

  if category:
    query = query.filter(category == models.Product.category)

  if low_stock:
    query = query.filter(models.Product.current_stock <= models)

  products = query.offset(skip).limit(limit).all()
  return products


@router.put("/products/{product_id}", response_model=schemas.Product)
async def update_product(
    product_id: int,
    product_update: schemas.ProductBase,
    db: Session = Depends(get_db),
    current_user: schemas.User = Depends(get_current_active_user)
):
  """Update product information"""
  if current_user.role not in ["admin", "manager", "stocker"]:
    raise HTTPException(status_code=403, detail="Insufficient permissions")

  db_product = db.query(models.Product).filter(models.Product.id == product_id).first()
  if not db_product:
    raise HTTPException(status_code=404, detail="Product not found")

  # Track stock change for logging
  stock_change = product_update.current_stock - db_product.current_stock

  # Update product
  for key, value in product_update.dict().items():
    setattr(db_product, key, value)

  # Recalculate margin
  if db_product.selling_price > 0 and db_product.cost_price > 0:
    db_product.margin_percentage = ((db_product.selling_price - db_product.cost_price) / db_product.cost_price) * 100

  db_product.updated_at = datetime.utcnow()

  # Log inventory change if stock changed
  if stock_change != 0:
    log = models.InventoryLog(
      product_id=product_id,
      change_type="adjustment" if stock_change > 0 else "sale",
      quantity_change=abs(stock_change),
      previous_stock=db_product.current_stock - stock_change,
      new_stock=db_product.current_stock,
      reason="Manual adjustment",
      user_id=current_user.id
    )
    db.add(log)

  db.commit()
  db.refresh(db_product)
  return db_product


@router.post("/restock/")
async def restock_product(
    product_id: int,
    quantity: float,
    reason: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: schemas.User = Depends(get_current_active_user)
):
  """Restock product inventory"""
  if current_user.role not in ["admin", "manager", "stocker"]:
    raise HTTPException(status_code=403, detail="Insufficient permissions")

  db_product = db.query(models.Product).filter(models.Product.id == product_id).first()
  if not db_product:
    raise HTTPException(status_code=404, detail="Product not found")

  # Update stock
  previous_stock = db_product.current_stock
  db_product.current_stock += quantity
  db_product.updated_at = datetime.utcnow()

  # Log restock
  log = models.InventoryLog(
    product_id=product_id,
    change_type="restock",
    quantity_change=quantity,
    previous_stock=previous_stock,
    new_stock=db_product.current_stock,
    reason=reason or "Manual restock",
    user_id=current_user.id
  )

  db.add(log)
  db.commit()

  return {
    "message": "Restock successful",
    "product_id": product_id,
    "previous_stock": previous_stock,
    "new_stock": db_product.current_stock,
    "quantity_added": quantity
  }


@router.get("/low-stock-alerts/")
async def get_low_stock_alerts(
    threshold: float = 0.2,  # Percentage of min stock
    db: Session = Depends(get_db),
    current_user: schemas.User = Depends(get_current_active_user)
):
  """Get low stock alerts"""
  products = db.query(models.Product).all()

  alerts = []
  for product in products:
    if product.current_stock <= product.min_stock:
      status = "critical"
    elif product.current_stock <= product.min_stock * 1.5:
      status = "low"
    elif product.current_stock >= product.max_stock * 0.9:
      status = "overstock"
    else:
      continue

    alerts.append(schemas.InventoryAlert(
      product_id=product.id,
      product_name=product.name,
      current_stock=product.current_stock,
      min_stock=product.min_stock,
      status=status
    ))

  return alerts