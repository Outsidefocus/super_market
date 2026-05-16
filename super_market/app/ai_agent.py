# app/ai_agent.py
from datetime import datetime, timedelta
from typing import List

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ai_models.demand_predictor import DemandPredictor
from ai_models.fraud_detecto import FraudDetector
from ai_models.price_optimizer import PriceOptimizer
from app import models, schemas
from app.auth import get_current_active_user
from app.database import get_db

router = APIRouter()

# Initialize AI models
demand_predictor = None
price_optimizer = None
fraud_detector = None


async def initialize_ai_models():
  """Initialize AI models"""
  global demand_predictor, price_optimizer, fraud_detector
  try:
    demand_predictor = DemandPredictor()
    price_optimizer = PriceOptimizer()
    fraud_detector = FraudDetector()
    print("AI models initialized successfully")
  except Exception as e:
    print(f"Error initializing AI models: {e}")


@router.post("/analyze-sales-pattern")
async def analyze_sales_pattern(
    days: int = 30,
    db: Session = Depends(get_db),
    current_user: schemas.User = Depends(get_current_active_user)
):
  """Analyze sales patterns using AI"""
  if current_user.role not in ["admin", "manager"]:
    raise HTTPException(status_code=403, detail="Insufficient permissions")

  try:
    # Get sales data
    end_date = datetime.utcnow()
    start_date = end_date - timedelta(days=days)

    sales = db.query(models.Sale).filter(
      models.Sale.created_at >= start_date,
      models.Sale.created_at <= end_date
    ).all()

    if not sales:
      return {"message": "No sales data found for analysis"}

    # Prepare data for analysis
    sales_data = []
    for sale in sales:
      sales_data.append({
        "timestamp": sale.created_at,
        "amount": sale.final_amount,
        "hour": sale.created_at.hour,
        "day_of_week": sale.created_at.weekday(),
        "payment_method": sale.payment_method
      })

    df = pd.DataFrame(sales_data)

    # AI Analysis
    peak_hours = demand_predictor.identify_peak_hours(df)
    weekly_trends = demand_predictor.analyze_weekly_patterns(df)

    return {
      "peak_hours": peak_hours,
      "weekly_trends": weekly_trends,
      "total_transactions": len(sales),
      "total_revenue": sum(s.final_amount for s in sales),
      "average_transaction": sum(s.final_amount for s in sales) / len(sales) if sales else 0
    }

  except Exception as e:
    raise HTTPException(status_code=500, detail=f"Analysis failed: {str(e)}")


@router.post("/optimize-pricing")
async def optimize_pricing(
    product_ids: List[int] = None,
    db: Session = Depends(get_db),
    current_user: schemas.User = Depends(get_current_active_user)
):
  """Get AI-optimized pricing recommendations"""
  if current_user.role not in ["admin", "manager"]:
    raise HTTPException(status_code=403, detail="Insufficient permissions")

  try:
    # Get products
    if product_ids:
      products = db.query(models.Product).filter(models.Product.id.in_(product_ids)).all()
    else:
      products = db.query(models.Product).all()

    recommendations = []

    for product in products:
      # Get sales history
      sales_items = db.query(models.SaleItem).filter(
        product.id == models.SaleItem.product_id
      ).limit(100).all()

      if not sales_items:
        continue

      # Prepare data for optimization
      sales_data = [{
        "price": item.unit_price,
        "quantity": item.quantity,
        "timestamp": item.sale.created_at
      } for item in sales_items]

      # Get AI recommendation
      optimized_price = price_optimizer.calculate_optimal_price(
        current_price=product.selling_price,
        cost_price=product.cost_price,
        sales_data=sales_data,
        current_stock=product.current_stock
      )

      # Calculate expected impact
      if optimized_price != product.selling_price:
        recommendation = {
          "product_id": product.id,
          "product_name": product.name,
          "current_price": product.selling_price,
          "recommended_price": optimized_price,
          "price_change_percent": ((optimized_price - product.selling_price) / product.selling_price) * 100,
          "expected_margin_improvement": price_optimizer.calculate_margin_improvement(
            product.cost_price, product.selling_price, optimized_price
          ),
          "confidence_score": 0.85  # Could be calculated by model
        }
        recommendations.append(recommendation)

    return {"recommendations": recommendations}

  except Exception as e:
    raise HTTPException(status_code=500, detail=f"Pricing optimization failed: {str(e)}")


@router.post("/predict-demand")
async def predict_demand(
    days_ahead: int = 7,
    db: Session = Depends(get_db),
    current_user: schemas.User = Depends(get_current_active_user)
):
  """Predict product demand for upcoming days"""
  if current_user.role not in ["admin", "manager"]:
    raise HTTPException(status_code=403, detail="Insufficient permissions")

  try:
    # Get historical sales data
    end_date = datetime.utcnow()
    start_date = end_date - timedelta(days=90)  # 3 months history

    sales_items = db.query(models.SaleItem).join(models.Sale).filter(
      models.Sale.created_at >= start_date,
      models.Sale.created_at <= end_date
    ).all()

    if not sales_items:
      return {"message": "Insufficient data for prediction"}

    # Prepare data
    demand_data = {}
    for item in sales_items:
      date_str = item.sale.created_at.date().isoformat()
      if item.product_id not in demand_data:
        demand_data[item.product_id] = {}
      if date_str not in demand_data[item.product_id]:
        demand_data[item.product_id][date_str] = 0
      demand_data[item.product_id][date_str] += item.quantity

    # Get predictions
    predictions = []
    for product_id, data in demand_data.items():
      product = db.query(models.Product).filter(models.Product.id == product_id).first()
      if not product:
        continue

      predicted_demand = demand_predictor.predict(
        historical_data=data,
        days_ahead=days_ahead,
        product_category=product.category
      )

      predictions.append({
        "product_id": product_id,
        "product_name": product.name,
        "category": product.category,
        "current_stock": product.current_stock,
        "predicted_demand": predicted_demand,
        "restock_recommendation": predicted_demand > product.current_stock * 0.7
      })

    return {"predictions": predictions}

  except Exception as e:
    raise HTTPException(status_code=500, detail=f"Demand prediction failed: {str(e)}")


@router.post("/detect-fraud")
async def detect_fraud_transactions(
    hours: int = 24,
    db: Session = Depends(get_db),
    current_user: schemas.User = Depends(get_current_active_user)
):
  """Detect potentially fraudulent transactions"""
  if current_user.role not in ["admin", "manager"]:
    raise HTTPException(status_code=403, detail="Insufficient permissions")

  try:
    # Get recent transactions
    start_time = datetime.utcnow() - timedelta(hours=hours)

    sales = db.query(models.Sale).filter(
      models.Sale.created_at >= start_time
    ).all()

    suspicious_transactions = []

    for sale in sales:
      # Get transaction details
      items = db.query(models.SaleItem).filter(models.SaleItem.sale_id == sale.id).all()

      transaction_data = {
        "transaction_id": sale.transaction_id,
        "amount": sale.final_amount,
        "item_count": len(items),
        "hour": sale.created_at.hour,
        "cashier_id": sale.cashier_id,
        "payment_method": sale.payment_method,
        "items": [{
          "product_id": item.product_id,
          "quantity": item.quantity,
          "price": item.unit_price
        } for item in items]
      }

      # Check for fraud patterns
      fraud_score = fraud_detector.analyze_transaction(transaction_data)

      if fraud_score > 0.7:  # High fraud probability
        suspicious_transactions.append({
          "transaction_id": sale.transaction_id,
          "amount": sale.final_amount,
          "fraud_score": fraud_score,
          "time": sale.created_at,
          "cashier_id": sale.cashier_id,
          "reasons": fraud_detector.get_fraud_indicators(transaction_data)
        })

        # Update sale record
        sale.fraud_score = fraud_score
        sale.unusual_pattern = True
        db.commit()

    return {
      "suspicious_transactions": suspicious_transactions,
      "total_checked": len(sales),
      "suspicious_count": len(suspicious_transactions)
    }

  except Exception as e:
    raise HTTPException(status_code=500, detail=f"Fraud detection failed: {str(e)}")


@router.get("/customer-segmentation")
async def segment_customers(
    db: Session = Depends(get_db),
    current_user: schemas.User = Depends(get_current_active_user)
):
  """Segment customers using AI clustering"""
  if current_user.role not in ["admin", "manager"]:
    raise HTTPException(status_code=403, detail="Insufficient permissions")

  try:
    customers = db.query(models.Customer).all()

    if not customers:
      return {"message": "No customers found"}

    # Prepare customer data
    customer_data = []
    for customer in customers:
      customer_data.append({
        "customer_id": customer.id,
        "total_spent": customer.total_spent,
        "visit_count": customer.visit_count,
        "average_transaction": customer.average_transaction,
        "days_since_last_visit": (datetime.utcnow() - customer.last_visit).days if customer.last_visit else 365
      })

    df = pd.DataFrame(customer_data)

    # Perform segmentation (simplified)
    # In production, use K-means or DBSCAN
    segments = []
    for idx, row in df.iterrows():
      if row['total_spent'] > 1000 and row['visit_count'] > 10:
        segment = "premium"
      elif row['total_spent'] > 500 or row['visit_count'] > 5:
        segment = "regular"
      else:
        segment = "new"

      segments.append({
        "customer_id": int(row['customer_id']),
        "segment": segment,
        "churn_risk": min(0.9, max(0.1, (row['days_since_last_visit'] / 90)))  # Simplified risk
      })

    return {"segments": segments}

  except Exception as e:
    raise HTTPException(status_code=500, detail=f"Customer segmentation failed: {str(e)}")