import 'dart:convert';

import 'package:http/http.dart' as http;

import '../config/api_config.dart';
import '../models/payment_models.dart';

class ApiException implements Exception {
  const ApiException(this.message, {this.statusCode});

  final String message;
  final int? statusCode;

  @override
  String toString() => message;
}

/// HTTP client communicating exclusively with the Muzifi FastAPI backend.
/// Never stores or sends Razorpay API secrets.
class PaymentApiService {
  PaymentApiService({http.Client? client, String? baseUrl})
      : _client = client ?? http.Client(),
        _baseUrl = baseUrl ?? ApiConfig.baseUrl;

  final http.Client _client;
  final String _baseUrl;

  Uri _uri(String path, [Map<String, String>? query]) {
    return Uri.parse('$_baseUrl$path').replace(queryParameters: query);
  }

  dynamic _decodeOrThrow(http.Response response) {
    final dynamic decoded =
        response.body.isNotEmpty ? jsonDecode(response.body) : null;
    if (response.statusCode >= 200 && response.statusCode < 300) {
      return decoded;
    }
    String message = 'Request failed with status ${response.statusCode}';
    if (decoded is Map<String, dynamic> && decoded['detail'] != null) {
      message = decoded['detail'].toString();
    }
    throw ApiException(message, statusCode: response.statusCode);
  }

  Future<List<ProductItem>> fetchProducts() async {
    final response = await _client
        .get(_uri('/api/products'))
        .timeout(const Duration(seconds: 15));
    final list = _decodeOrThrow(response) as List<dynamic>;
    return list
        .map((e) => ProductItem.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<CreateOrderResponse> createOrder({
    required String productId,
    required String customerName,
    required String customerEmail,
    required String customerPhone,
    int? expectedAmountPaise,
  }) async {
    final body = <String, dynamic>{
      'product_id': productId,
      'customer_name': customerName,
      'customer_email': customerEmail,
      'customer_phone': customerPhone,
      if (expectedAmountPaise != null)
        'expected_amount_paise': expectedAmountPaise,
    };

    final response = await _client
        .post(
          _uri('/api/payments/create-order'),
          headers: const {'Content-Type': 'application/json'},
          body: jsonEncode(body),
        )
        .timeout(const Duration(seconds: 20));
    final data = _decodeOrThrow(response) as Map<String, dynamic>;
    return CreateOrderResponse.fromJson(data);
  }

  Future<OrderStatusModel> verifyPayment({
    required String orderId,
    required String razorpayOrderId,
    required String razorpayPaymentId,
    required String razorpaySignature,
  }) async {
    final response = await _client
        .post(
          _uri('/api/payments/verify'),
          headers: const {'Content-Type': 'application/json'},
          body: jsonEncode({
            'order_id': orderId,
            'razorpay_order_id': razorpayOrderId,
            'razorpay_payment_id': razorpayPaymentId,
            'razorpay_signature': razorpaySignature,
          }),
        )
        .timeout(const Duration(seconds: 20));
    final data = _decodeOrThrow(response) as Map<String, dynamic>;
    return OrderStatusModel.fromJson(data);
  }

  Future<OrderStatusModel> getOrderStatus(String orderId) async {
    final response = await _client
        .get(_uri('/api/payments/$orderId/status'))
        .timeout(const Duration(seconds: 15));
    final data = _decodeOrThrow(response) as Map<String, dynamic>;
    return OrderStatusModel.fromJson(data);
  }

  Future<CreateOrderResponse> retryOrder(String orderId) async {
    final response = await _client
        .post(_uri('/api/payments/$orderId/retry'))
        .timeout(const Duration(seconds: 20));
    final data = _decodeOrThrow(response) as Map<String, dynamic>;
    return CreateOrderResponse.fromJson(data);
  }

  Future<OrderStatusModel> cancelOrder({
    required String orderId,
    String? razorpayOrderId,
    String reason = 'User cancelled checkout',
  }) async {
    final response = await _client
        .post(
          _uri('/api/payments/$orderId/cancel'),
          headers: const {'Content-Type': 'application/json'},
          body: jsonEncode({
            if (razorpayOrderId != null) 'razorpay_order_id': razorpayOrderId,
            'reason': reason,
          }),
        )
        .timeout(const Duration(seconds: 15));
    final data = _decodeOrThrow(response) as Map<String, dynamic>;
    return OrderStatusModel.fromJson(data);
  }

  Future<List<OrderStatusModel>> getPaymentHistory({String? statusFilter}) async {
    final query = (statusFilter != null && statusFilter != 'ALL')
        ? {'status': statusFilter}
        : null;
    final response = await _client
        .get(_uri('/api/payments/history', query))
        .timeout(const Duration(seconds: 15));
    final data = _decodeOrThrow(response) as Map<String, dynamic>;
    final orders = data['orders'] as List<dynamic>? ?? const [];
    return orders
        .map((item) => OrderStatusModel.fromJson(item as Map<String, dynamic>))
        .toList();
  }

  Future<RefundModel> requestRefund(String orderId) async {
    final response = await _client
        .post(
          _uri('/api/payments/$orderId/refund'),
          headers: const {'Content-Type': 'application/json'},
          body: jsonEncode(<String, dynamic>{}),
        )
        .timeout(const Duration(seconds: 20));
    final data = _decodeOrThrow(response) as Map<String, dynamic>;
    return RefundModel.fromJson(data);
  }
}
