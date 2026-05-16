# ai_models/price_optimizer.py
import numpy as np
from typing import List, Dict, Any
from datetime import datetime


class PriceOptimizer:
  def __init__(self):
    self.price_elasticity_map = {
      'electronics': -1.5,  # Elastic
      'groceries': -0.5,  # Inelastic
      'clothing': -1.2,  # Elastic
      'beverages': -0.8,  # Slightly inelastic
      'snacks': -1.0,  # Unit elastic
      'household': -0.7,  # Inelastic
      'default': -0.9
    }

  def calculate_optimal_price(self, current_price: float, cost_price: float,
                              sales_data: List[Dict], current_stock: float) -> float:
    """Calculate optimal price using price elasticity and demand data"""
    try:
      # Calculate price elasticity from historical data
      elasticity = self._estimate_price_elasticity(sales_data, current_price)

      # Calculate margin
      current_margin = current_price - cost_price

      # Consider stock levels
      stock_factor = self._calculate_stock_factor(current_stock)

      # Calculate optimal price using modified Lerner index
      optimal_price = self._calculate_lerner_price(cost_price, elasticity, stock_factor)

      # Apply constraints
      optimal_price = self._apply_price_constraints(
        optimal_price, cost_price, current_price
      )

      return round(optimal_price, 2)

    except Exception as e:
      print(f"Price optimization error: {e}")
      return current_price

  def _estimate_price_elasticity(self, sales_data: List[Dict], current_price: float) -> float:
    """Estimate price elasticity from sales data"""
    if len(sales_data) < 10:
      return self.price_elasticity_map.get('default', -1.0)

    # Simple elasticity estimation
    prices = [sale['price'] for sale in sales_data]
    quantities = [sale['quantity'] for sale in sales_data]

    if len(set(prices)) < 2:
      return self.price_elasticity_map.get('default', -1.0)

    # Calculate percentage changes
    price_changes = []
    quantity_changes = []

    for i in range(1, len(sales_data)):
      price_pct = (prices[i] - prices[i - 1]) / prices[i - 1]
      quantity_pct = (quantities[i] - quantities[i - 1]) / quantities[i - 1]

      if abs(price_pct) > 0.01:  # Only consider significant changes
        price_changes.append(price_pct)
        quantity_changes.append(quantity_pct)

    if not price_changes:
      return self.price_elasticity_map.get('default', -1.0)

    # Calculate elasticity
    elasticity = np.mean([q / p for q, p in zip(quantity_changes, price_changes)])

    # Bound elasticity
    return max(-3.0, min(-0.1, elasticity))

  def _calculate_stock_factor(self, current_stock: float) -> float:
    """Adjust price based on stock levels"""
    if current_stock < 10:
      return 1.1  # Increase price when stock is low
    elif current_stock > 100:
      return 0.95  # Decrease price when overstocked
    else:
      return 1.0

  def _calculate_lerner_price(self, cost: float, elasticity: float, stock_factor: float) -> float:
    """Calculate price using Lerner index formula"""
    if elasticity >= 0:
      return cost * 1.5  # Fallback markup

    # Lerner Index: (P - MC)/P = 1/|e|
    # Where MC = marginal cost (approximated as cost_price)
    optimal_markup = 1 / abs(elasticity)
    price = cost / (1 - optimal_markup)

    # Apply stock factor
    price *= stock_factor

    return price

  def _apply_price_constraints(self, optimal_price: float, cost: float, current_price: float) -> float:
    """Apply business constraints to price"""
    # Minimum markup: 10%
    min_price = cost * 1.1

    # Maximum markup: 200%
    max_price = cost * 3.0

    # Don't change price too drastically (max 20% change)
    max_change = current_price * 0.2
    bounded_price = max(
      current_price - max_change,
      min(current_price + max_change, optimal_price)
    )

    # Apply absolute bounds
    final_price = max(min_price, min(max_price, bounded_price))

    return final_price

  def calculate_margin_improvement(self, cost: float, current_price: float, new_price: float) -> Dict[str, float]:
    """Calculate expected margin improvement"""
    current_margin = current_price - cost
    new_margin = new_price - cost

    margin_change = new_margin - current_margin
    margin_change_percent = (margin_change / current_margin * 100) if current_margin > 0 else 0

    # Estimate demand change (assuming elasticity of -1)
    price_change_percent = (new_price - current_price) / current_price * 100
    estimated_demand_change = -price_change_percent  # Simple assumption

    return {
      "current_margin": round(current_margin, 2),
      "new_margin": round(new_margin, 2),
      "margin_change_percent": round(margin_change_percent, 2),
      "estimated_demand_change": round(estimated_demand_change, 2),
      "estimated_revenue_change": round(estimated_demand_change + price_change_percent, 2)
    }