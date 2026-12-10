// Strongly-typed Dart models matching FastAPI backend JSON responses.

class ProductItem {
  const ProductItem({
    required this.id,
    required this.name,
    this.description,
    required this.amountPaise,
    required this.currency,
    required this.isActive,
  });

  final String id;
  final String name;
  final String? description;
  final int amountPaise;
  final String currency;
  final bool isActive;

  factory ProductItem.fromJson(Map<String, dynamic> json) {
    return ProductItem(
      id: json['id'] as String,
      name: json['name'] as String,
      description: json['description'] as String?,
      amountPaise: json['amount_paise'] as int,
      currency: json['currency'] as String,
      isActive: json['is_active'] as bool? ?? true,
    );
  }
}

class CreateOrderResponse {
  const CreateOrderResponse({
    required this.orderId,
    required this.internalReceipt,
    required this.productId,
    required this.productName,
    required this.amountPaise,
    required this.currency,
    required this.status,
    required this.attemptNumber,
    required this.razorpayOrderId,
    required this.razorpayKeyId,
    required this.customerName,
    required this.customerEmail,
    required this.customerPhone,
  });

  final String orderId;
  final String internalReceipt;
  final String productId;
  final String productName;
  final int amountPaise;
  final String currency;
  final String status;
  final int attemptNumber;
  final String razorpayOrderId;
  final String razorpayKeyId;
  final String customerName;
  final String customerEmail;
  final String customerPhone;

  factory CreateOrderResponse.fromJson(Map<String, dynamic> json) {
    return CreateOrderResponse(
      orderId: json['order_id'] as String,
      internalReceipt: json['internal_receipt'] as String,
      productId: json['product_id'] as String,
      productName: json['product_name'] as String,
      amountPaise: json['amount_paise'] as int,
      currency: json['currency'] as String,
      status: json['status'] as String,
      attemptNumber: json['attempt_number'] as int,
      razorpayOrderId: json['razorpay_order_id'] as String,
      razorpayKeyId: json['razorpay_key_id'] as String,
      customerName: json['customer_name'] as String,
      customerEmail: json['customer_email'] as String,
      customerPhone: json['customer_phone'] as String,
    );
  }
}

class PaymentAttemptItem {
  const PaymentAttemptItem({
    required this.id,
    required this.attemptNumber,
    required this.razorpayOrderId,
    this.razorpayPaymentId,
    required this.status,
    this.verificationSource,
    this.failureCode,
    this.failureReason,
    required this.createdAt,
    required this.updatedAt,
  });

  final String id;
  final int attemptNumber;
  final String razorpayOrderId;
  final String? razorpayPaymentId;
  final String status;
  final String? verificationSource;
  final String? failureCode;
  final String? failureReason;
  final DateTime createdAt;
  final DateTime updatedAt;

  factory PaymentAttemptItem.fromJson(Map<String, dynamic> json) {
    return PaymentAttemptItem(
      id: json['id'] as String,
      attemptNumber: json['attempt_number'] as int,
      razorpayOrderId: json['razorpay_order_id'] as String,
      razorpayPaymentId: json['razorpay_payment_id'] as String?,
      status: json['status'] as String,
      verificationSource: json['verification_source'] as String?,
      failureCode: json['failure_code'] as String?,
      failureReason: json['failure_reason'] as String?,
      createdAt: DateTime.parse(json['created_at'] as String),
      updatedAt: DateTime.parse(json['updated_at'] as String),
    );
  }
}

class OrderStatusModel {
  const OrderStatusModel({
    required this.orderId,
    required this.internalReceipt,
    required this.productId,
    required this.productName,
    required this.amountPaise,
    required this.currency,
    required this.status,
    required this.customerName,
    required this.customerEmail,
    required this.customerPhone,
    this.latestRazorpayOrderId,
    this.latestRazorpayPaymentId,
    this.refundId,
    this.refundStatus,
    this.refundAmountPaise,
    required this.createdAt,
    required this.updatedAt,
    required this.attempts,
  });

  final String orderId;
  final String internalReceipt;
  final String productId;
  final String productName;
  final int amountPaise;
  final String currency;
  final String status;
  final String customerName;
  final String customerEmail;
  final String customerPhone;
  final String? latestRazorpayOrderId;
  final String? latestRazorpayPaymentId;
  final String? refundId;
  final String? refundStatus;
  final int? refundAmountPaise;
  final DateTime createdAt;
  final DateTime updatedAt;
  final List<PaymentAttemptItem> attempts;

  factory OrderStatusModel.fromJson(Map<String, dynamic> json) {
    final rawAttempts = json['attempts'] as List<dynamic>? ?? const [];
    return OrderStatusModel(
      orderId: json['order_id'] as String,
      internalReceipt: json['internal_receipt'] as String,
      productId: json['product_id'] as String,
      productName: json['product_name'] as String,
      amountPaise: json['amount_paise'] as int,
      currency: json['currency'] as String,
      status: json['status'] as String,
      customerName: json['customer_name'] as String,
      customerEmail: json['customer_email'] as String,
      customerPhone: json['customer_phone'] as String,
      latestRazorpayOrderId: json['latest_razorpay_order_id'] as String?,
      latestRazorpayPaymentId: json['latest_razorpay_payment_id'] as String?,
      refundId: json['refund_id'] as String?,
      refundStatus: json['refund_status'] as String?,
      refundAmountPaise: json['refund_amount_paise'] as int?,
      createdAt: DateTime.parse(json['created_at'] as String),
      updatedAt: DateTime.parse(json['updated_at'] as String),
      attempts: rawAttempts
          .map((item) => PaymentAttemptItem.fromJson(item as Map<String, dynamic>))
          .toList(),
    );
  }
}

class RefundModel {
  const RefundModel({
    required this.orderId,
    required this.razorpayPaymentId,
    required this.refundId,
    required this.refundStatus,
    required this.refundAmountPaise,
    required this.currency,
  });

  final String orderId;
  final String razorpayPaymentId;
  final String refundId;
  final String refundStatus;
  final int refundAmountPaise;
  final String currency;

  factory RefundModel.fromJson(Map<String, dynamic> json) {
    return RefundModel(
      orderId: json['order_id'] as String,
      razorpayPaymentId: json['razorpay_payment_id'] as String,
      refundId: json['refund_id'] as String,
      refundStatus: json['refund_status'] as String,
      refundAmountPaise: json['refund_amount_paise'] as int,
      currency: json['currency'] as String,
    );
  }
}
