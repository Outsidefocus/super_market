# ai_models/fraud_detector.py
import numpy as np
from datetime import datetime
from typing import Dict, List, Any


class FraudDetector:
  def __init__(self):
    self.fraud_patterns = self._load_fraud_patterns()

  def _load_fraud_patterns(self):
    """Define known fraud patterns"""
    return {
      'unusual_hours': {'start': 23, 'end': 5},  # Late night transactions
      'high_value': {'threshold': 500},  # High value transactions
      'rapid_transactions': {'count': 5, 'minutes': 10},  # Many transactions in short time
      'return_pattern': {'ratio': 0.3},  # High return rate
      'multiple_voids': {'count': 3},  # Multiple voided transactions
    }

  def analyze_transaction(self, transaction_data: Dict) -> float:
    """Analyze transaction for fraud indicators"""
    fraud_score = 0.0
    indicators = []

    # Check for unusual hours
    if self._check_unusual_hours(transaction_data.get('hour', 12)):
      fraud_score += 0.2
      indicators.append('unusual_hours')

    # Check for high value
    if self._check_high_value(transaction_data.get('amount', 0)):
      fraud_score += 0.15
      indicators.append('high_value')

    # Check item patterns
    if self._check_suspicious_items(transaction_data.get('items', [])):
      fraud_score += 0.25
      indicators.append('suspicious_items')

    # Check payment method
    if self._check_payment_method(transaction_data.get('payment_method', 'cash')):
      fraud_score += 0.1
      indicators.append('suspicious_payment')

    # Check transaction size
    if self._check_transaction_size(transaction_data):
      fraud_score += 0.2
      indicators.append('unusual_size')

    # Add randomness factor (real systems would have more sophisticated logic)
    transaction_data['fraud_indicators'] = indicators

    return min(1.0, fraud_score)

  def _check_unusual_hours(self, hour: int) -> bool:
    """Check if transaction is at unusual hours"""
    pattern = self.fraud_patterns['unusual_hours']
    return hour >= pattern['start'] or hour <= pattern['end']

  def _check_high_value(self, amount: float) -> bool:
    """Check if transaction value is unusually high"""
    threshold = self.fraud_patterns['high_value']['threshold']
    return amount > threshold

  def _check_suspicious_items(self, items: List[Dict]) -> bool:
    """Check for suspicious item combinations"""
    if not items:
      return False

    # Check for multiple high-value items
    high_value_items = [item for item in items if item.get('price', 0) > 50]
    if len(high_value_items) > 3:
      return True

    # Check for suspicious quantities
    for item in items:
      if item.get('quantity', 1) > 10:  # Unusually large quantity
        return True

    return False

  def _check_payment_method(self, method: str) -> bool:
    """Check for suspicious payment methods"""
    # In real system, this would check against known patterns
    suspicious_methods = ['multiple_cards', 'split_payment', 'suspicious_card']
    return method in suspicious_methods

  def _check_transaction_size(self, transaction_data: Dict) -> bool:
    """Check for unusual transaction size"""
    amount = transaction_data.get('amount', 0)
    item_count = transaction_data.get('item_count', 0)

    if item_count == 0:
      return False

    average_item_price = amount / item_count

    # Check for unusually high or low average item price
    if average_item_price > 100:  # Average item price > $100
      return True
    if average_item_price < 1:  # Average item price < $1
      return True

    return False

  def get_fraud_indicators(self, transaction_data: Dict) -> List[str]:
    """Get list of fraud indicators for a transaction"""
    return transaction_data.get('fraud_indicators', [])