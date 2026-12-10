import 'package:razorpay_flutter/razorpay_flutter.dart';

import '../models/payment_models.dart';
import 'payment_api_service.dart';

typedef CheckoutStateCallback = void Function(bool busy, String? message);
typedef CheckoutCompletedCallback = void Function(OrderStatusModel orderStatus);
typedef CheckoutErrorCallback = void Function(String message);

/// Shared Razorpay Checkout lifecycle manager used by both initial Pay Now
/// and Retry flows so checkout listener and verification logic is never duplicated.
class MuzifiCheckoutController {
  MuzifiCheckoutController({
    required PaymentApiService apiService,
    required this.onBusyChanged,
    required this.onCompleted,
    required this.onError,
  })  : _apiService = apiService,
        _razorpay = Razorpay() {
    _razorpay.on(Razorpay.EVENT_PAYMENT_SUCCESS, _handlePaymentSuccess);
    _razorpay.on(Razorpay.EVENT_PAYMENT_ERROR, _handlePaymentError);
    _razorpay.on(Razorpay.EVENT_EXTERNAL_WALLET, _handleExternalWallet);
  }

  final PaymentApiService _apiService;
  final Razorpay _razorpay;
  final CheckoutStateCallback onBusyChanged;
  final CheckoutCompletedCallback onCompleted;
  final CheckoutErrorCallback onError;

  CreateOrderResponse? _activeOrder;

  void openCheckout(CreateOrderResponse order) {
    _activeOrder = order;
    final options = <String, dynamic>{
      'key': order.razorpayKeyId,
      'amount': order.amountPaise,
      'currency': order.currency,
      'name': 'Muzifi',
      'description': '${order.productName} (Attempt #${order.attemptNumber})',
      'order_id': order.razorpayOrderId,
      'timeout': 180,
      'prefill': {
        'name': order.customerName,
        'contact': order.customerPhone,
        'email': order.customerEmail,
      },
      'notes': {
        'internal_order_id': order.orderId,
        'internal_receipt': order.internalReceipt,
      },
    };

    try {
      _razorpay.open(options);
    } catch (e) {
      onError('Unable to launch Razorpay Checkout: $e');
    }
  }

  Future<void> _handlePaymentSuccess(PaymentSuccessResponse response) async {
    final active = _activeOrder;
    if (active == null) return;

    final rzpOrderId = response.orderId ?? active.razorpayOrderId;
    final rzpPaymentId = response.paymentId;
    final rzpSignature = response.signature;

    if (rzpPaymentId == null || rzpSignature == null) {
      onError('Incomplete payment response from Razorpay SDK.');
      return;
    }

    onBusyChanged(true, 'Verifying payment signature with server...');
    try {
      final verified = await _apiService.verifyPayment(
        orderId: active.orderId,
        razorpayOrderId: rzpOrderId,
        razorpayPaymentId: rzpPaymentId,
        razorpaySignature: rzpSignature,
      );
      onBusyChanged(false, null);
      onCompleted(verified);
    } catch (e) {
      onBusyChanged(false, null);
      onError('Server verification failed: $e');
    }
  }

  Future<void> _handlePaymentError(PaymentFailureResponse response) async {
    final active = _activeOrder;
    if (active == null) return;

    final isCancelled = response.code == Razorpay.PAYMENT_CANCELLED;
    onBusyChanged(
      true,
      isCancelled
          ? 'Recording cancelled checkout...'
          : 'Syncing payment failure from gateway...',
    );

    try {
      final OrderStatusModel updated;
      if (isCancelled) {
        updated = await _apiService.cancelOrder(
          orderId: active.orderId,
          razorpayOrderId: active.razorpayOrderId,
          reason: response.message ?? 'User cancelled Razorpay checkout',
        );
      } else {
        // Sync with backend/gateway so authoritative FAILED/PENDING status is recorded
        updated = await _apiService.getOrderStatus(active.orderId);
      }
      onBusyChanged(false, null);
      onCompleted(updated);
    } catch (e) {
      onBusyChanged(false, null);
      onError('Payment failed (${response.code}): ${response.message ?? e}');
    }
  }

  void _handleExternalWallet(ExternalWalletResponse response) {
    onError(
      'External wallet selected (${response.walletName ?? 'unknown'}). '
      'Refresh status after completing wallet flow.',
    );
  }

  void dispose() {
    _razorpay.clear();
  }
}
