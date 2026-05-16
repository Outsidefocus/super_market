# app/schemas.py
from pydantic import BaseModel, EmailStr, Field
from typing import Optional, List, Dict, Any
from datetime import datetime


# User schemas
class UserBase(BaseModel):
  username: str
  email: EmailStr
  full_name: str
  role: str = "cashier"


class UserCreate(UserBase):
  password: str


class UserLogin(BaseModel):
  username: str
  password: str


class User(UserBase):
  id: int
  is_active: bool
  created_at: datetime

  class Config:
    from_attributes = True


# Product schemas
class ProductBase(BaseModel):
  barcode: str
  name: str
  description: Optional[str] = None
  category: str
  brand: Optional[str] = None
  unit: str
  cost_price: float
  selling_price: float
  current_stock: float = 0
  min_stock: float = 10
  max_stock: float = 1000


class ProductCreate(ProductBase):
  pass


class Product(ProductBase):
  id: int
  margin_percentage: float
  demand_score: float
  price_sensitivity: float
  seasonal_factor: float
  created_at: datetime
  updated_at: datetime

  class Config:
    from_attributes = True


# Sale schemas
class SaleItemCreate(BaseModel):
  product_id: int
  quantity: float
  unit_price: Optional[float] = None


class SaleCreate(BaseModel):
  customer_id: Optional[int] = None
  payment_method: str = "cash"
  items: List[SaleItemCreate]


class Sale(BaseModel):
  id: int
  transaction_id: str
  cashier_id: int
  total_amount: float
  discount_amount: float
  tax_amount: float
  final_amount: float
  payment_method: str
  fraud_score: float
  created_at: datetime

  class Config:
    from_attributes = True


# AI Recommendation schemas
class AIRecommendationBase(BaseModel):
  recommendation_type: str
  target_id: int
  target_type: str
  recommendation: Dict[str, Any]
  confidence_score: float


class AIRecommendation(AIRecommendationBase):
  id: int
  status: str
  created_at: datetime

  class Config:
    from_attributes = True


# Analytics schemas
class SalesTrend(BaseModel):
  period: str
  total_sales: float
  transaction_count: int
  average_transaction: float


class InventoryAlert(BaseModel):
  product_id: int
  product_name: str
  current_stock: float
  min_stock: float
  status: str  # low, critical, overstock