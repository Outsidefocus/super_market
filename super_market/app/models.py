# app/models.py
from sqlalchemy import Column, Integer, String, Float, DateTime, Boolean, ForeignKey, Text, JSON
from sqlalchemy.orm import relationship
from datetime import datetime
from app.database import Base


class User(Base):
  __tablename__ = "users"

  id = Column(Integer, primary_key=True, index=True)
  username = Column(String(50), unique=True, index=True)
  email = Column(String(100), unique=True, index=True)
  full_name = Column(String(100))
  hashed_password = Column(String(200))
  role = Column(String(20), default="cashier")  # admin, manager, cashier, stocker
  is_active = Column(Boolean, default=True)
  created_at = Column(DateTime, default=datetime.utcnow)

  sales = relationship("Sale", back_populates="cashier")
  admission_logs = relationship("AdmissionLog", back_populates="user")


class Product(Base):
  __tablename__ = "products"

  id = Column(Integer, primary_key=True, index=True)
  barcode = Column(String(50), unique=True, index=True)
  name = Column(String(100))
  description = Column(Text)
  category = Column(String(50))
  brand = Column(String(50))
  unit = Column(String(20))  # kg, liter, piece, etc.

  # Pricing
  cost_price = Column(Float)  # Wholesale price
  selling_price = Column(Float)
  margin_percentage = Column(Float)

  # Stock
  current_stock = Column(Float, default=0)
  min_stock = Column(Float, default=10)
  max_stock = Column(Float, default=1000)

  # AI Fields
  demand_score = Column(Float, default=0)  # AI predicted demand
  price_sensitivity = Column(Float, default=0)  # AI calculated
  seasonal_factor = Column(Float, default=1.0)

  created_at = Column(DateTime, default=datetime.utcnow)
  updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

  sale_items = relationship("SaleItem", back_populates="product")
  inventory_logs = relationship("InventoryLog", back_populates="product")
  price_history = relationship("PriceHistory", back_populates="product")


class Sale(Base):
  __tablename__ = "sales"

  id = Column(Integer, primary_key=True, index=True)
  transaction_id = Column(String(50), unique=True, index=True)
  cashier_id = Column(Integer, ForeignKey("users.id"))
  customer_id = Column(Integer, ForeignKey("customers.id"), nullable=True)

  total_amount = Column(Float, default=0)
  discount_amount = Column(Float, default=0)
  tax_amount = Column(Float, default=0)
  final_amount = Column(Float, default=0)
  payment_method = Column(String(20))  # cash, card, mobile
  payment_status = Column(String(20), default="completed")

  # AI Fields
  fraud_score = Column(Float, default=0)
  unusual_pattern = Column(Boolean, default=False)

  created_at = Column(DateTime, default=datetime.utcnow)

  cashier = relationship("User", back_populates="sales")
  customer = relationship("Customer", back_populates="sales")
  items = relationship("SaleItem", back_populates="sale")


class SaleItem(Base):
  __tablename__ = "sale_items"

  id = Column(Integer, primary_key=True, index=True)
  sale_id = Column(Integer, ForeignKey("sales.id"))
  product_id = Column(Integer, ForeignKey("products.id"))

  quantity = Column(Float)
  unit_price = Column(Float)
  total_price = Column(Float)
  profit = Column(Float)  # (unit_price - cost_price) * quantity

  product = relationship("Product", back_populates="sale_items")
  sale = relationship("Sale", back_populates="items")


class Customer(Base):
  __tablename__ = "customers"

  id = Column(Integer, primary_key=True, index=True)
  customer_code = Column(String(50), unique=True, index=True)
  name = Column(String(100))
  phone = Column(String(20), nullable=True)
  email = Column(String(100), nullable=True)

  # Customer analytics
  total_spent = Column(Float, default=0)
  visit_count = Column(Integer, default=0)
  average_transaction = Column(Float, default=0)
  last_visit = Column(DateTime, nullable=True)

  # AI Fields
  customer_segment = Column(String(30))  # regular, premium, new, etc.
  churn_risk = Column(Float, default=0)

  created_at = Column(DateTime, default=datetime.utcnow)

  sales = relationship("Sale", back_populates="customer")
  admission_logs = relationship("AdmissionLog", back_populates="customer")


class InventoryLog(Base):
  __tablename__ = "inventory_logs"

  id = Column(Integer, primary_key=True, index=True)
  product_id = Column(Integer, ForeignKey("products.id"))
  change_type = Column(String(20))  # restock, sale, adjustment, damage, return
  quantity_change = Column(Float)
  previous_stock = Column(Float)
  new_stock = Column(Float)
  reason = Column(Text, nullable=True)
  user_id = Column(Integer, ForeignKey("users.id"))

  created_at = Column(DateTime, default=datetime.utcnow)

  product = relationship("Product", back_populates="inventory_logs")
  user = relationship("User")


class PriceHistory(Base):
  __tablename__ = "price_history"

  id = Column(Integer, primary_key=True, index=True)
  product_id = Column(Integer, ForeignKey("products.id"))
  old_price = Column(Float)
  new_price = Column(Float)
  change_reason = Column(String(50))  # ai_optimization, manual, competitor, cost_change
  ai_recommendation = Column(JSON, nullable=True)

  created_at = Column(DateTime, default=datetime.utcnow)

  product = relationship("Product", back_populates="price_history")


class AdmissionLog(Base):
  __tablename__ = "admission_logs"

  id = Column(Integer, primary_key=True, index=True)
  customer_id = Column(Integer, ForeignKey("customers.id"), nullable=True)
  user_id = Column(Integer, ForeignKey("users.id"))
  entry_time = Column(DateTime, default=datetime.utcnow)
  exit_time = Column(DateTime, nullable=True)
  duration_minutes = Column(Float, nullable=True)

  # AI Analysis
  visit_pattern = Column(String(30), nullable=True)  # regular, rush_hour, etc.

  customer = relationship("Customer", back_populates="admission_logs")
  user = relationship("User", back_populates="admission_logs")


class AIRecommendation(Base):
  __tablename__ = "ai_recommendations"

  id = Column(Integer, primary_key=True, index=True)
  recommendation_type = Column(String(50))  # pricing, restocking, promotion, etc.
  target_id = Column(Integer)  # product_id, category, etc.
  target_type = Column(String(30))  # product, category, customer
  recommendation = Column(JSON)
  confidence_score = Column(Float)
  status = Column(String(20), default="pending")  # pending, approved, rejected, implemented

  created_at = Column(DateTime, default=datetime.utcnow)
  implemented_at = Column(DateTime, nullable=True)