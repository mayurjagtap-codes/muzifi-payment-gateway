import 'package:flutter/material.dart';

import '../models/payment_models.dart';
import '../services/payment_api_service.dart';
import '../services/razorpay_checkout_controller.dart';
import '../utils/formatters.dart';
import '../widgets/status_badge.dart';
import 'transaction_history_screen.dart';

/// Displays verified order status, preserved payment attempts, Retry button,
/// Refresh status sync, and optional Sandbox Refund action.
class PaymentResultScreen extends StatefulWidget {
  const PaymentResultScreen({
    super.key,
    required this.initialOrder,
    required this.apiService,
  });

  final OrderStatusModel initialOrder;
  final PaymentApiService apiService;

  @override
  State<PaymentResultScreen> createState() => _PaymentResultScreenState();
}

class _PaymentResultScreenState extends State<PaymentResultScreen> {
  late OrderStatusModel _order;
  late final MuzifiCheckoutController _checkoutController;
  bool _isBusy = false;
  String? _busyMessage;

  @override
  void initState() {
    super.initState();
    _order = widget.initialOrder;
    _checkoutController = MuzifiCheckoutController(
      apiService: widget.apiService,
      onBusyChanged: (busy, message) {
        if (!mounted) return;
        setState(() {
          _isBusy = busy;
          _busyMessage = message;
        });
      },
      onCompleted: (updatedOrder) {
        if (!mounted) return;
        setState(() {
          _order = updatedOrder;
        });
      },
      onError: (msg) {
        if (!mounted) return;
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(msg), backgroundColor: Colors.red.shade700),
        );
      },
    );
  }

  @override
  void dispose() {
    _checkoutController.dispose();
    super.dispose();
  }

  Future<void> _refreshStatus() async {
    setState(() {
      _isBusy = true;
      _busyMessage = 'Syncing status with backend & Razorpay...';
    });
    try {
      final latest = await widget.apiService.getOrderStatus(_order.orderId);
      if (!mounted) return;
      setState(() {
        _order = latest;
      });
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Refresh failed: $e')),
      );
    } finally {
      if (mounted) {
        setState(() {
          _isBusy = false;
          _busyMessage = null;
        });
      }
    }
  }

  Future<void> _retryPayment() async {
    setState(() {
      _isBusy = true;
      _busyMessage = 'Creating new payment attempt...';
    });
    try {
      final retryOrder = await widget.apiService.retryOrder(_order.orderId);
      if (!mounted) return;
      setState(() {
        _isBusy = false;
        _busyMessage = null;
      });
      _checkoutController.openCheckout(retryOrder);
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _isBusy = false;
        _busyMessage = null;
      });
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('Retry blocked: $e'),
          backgroundColor: Colors.red.shade700,
        ),
      );
    }
  }

  Future<void> _requestRefund() async {
    setState(() {
      _isBusy = true;
      _busyMessage = 'Requesting sandbox refund via Razorpay...';
    });
    try {
      final refund = await widget.apiService.requestRefund(_order.orderId);
      final refreshed = await widget.apiService.getOrderStatus(_order.orderId);
      if (!mounted) return;
      setState(() {
        _order = refreshed;
      });
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            'Refund ${refund.refundId} status: ${refund.refundStatus}',
          ),
        ),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('Refund failed: $e'),
          backgroundColor: Colors.red.shade700,
        ),
      );
    } finally {
      if (mounted) {
        setState(() {
          _isBusy = false;
          _busyMessage = null;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final isCaptured = _order.status == 'CAPTURED';

    return Scaffold(
      appBar: AppBar(
        title: const Text('Payment Result'),
        actions: [
          IconButton(
            tooltip: 'Refresh status',
            onPressed: _isBusy ? null : _refreshStatus,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: Stack(
        children: [
          ListView(
            padding: const EdgeInsets.all(16),
            children: [
              _buildSummaryCard(),
              const SizedBox(height: 16),
              _buildActionButtons(isCaptured),
              const SizedBox(height: 20),
              Text(
                'Payment Attempts (${_order.attempts.length})',
                style: Theme.of(context).textTheme.titleMedium?.copyWith(
                      fontWeight: FontWeight.bold,
                    ),
              ),
              const SizedBox(height: 8),
              ..._order.attempts.map(_buildAttemptCard),
            ],
          ),
          if (_isBusy)
            Container(
              color: Colors.black45,
              child: Center(
                child: Card(
                  margin: const EdgeInsets.all(24),
                  child: Padding(
                    padding: const EdgeInsets.all(20),
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        const CircularProgressIndicator(),
                        const SizedBox(height: 12),
                        Text(_busyMessage ?? 'Processing...'),
                      ],
                    ),
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }

  Widget _buildSummaryCard() {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Expanded(
                  child: Text(
                    _order.productName,
                    style: Theme.of(context).textTheme.titleLarge?.copyWith(
                          fontWeight: FontWeight.bold,
                        ),
                  ),
                ),
                StatusBadge(status: _order.status),
              ],
            ),
            const SizedBox(height: 8),
            Text(
              formatInrFromPaise(_order.amountPaise),
              style: Theme.of(context).textTheme.headlineMedium?.copyWith(
                    fontWeight: FontWeight.w800,
                    color: Theme.of(context).colorScheme.primary,
                  ),
            ),
            const Divider(height: 24),
            _infoRow('Receipt', _order.internalReceipt),
            _infoRow('Order ID', _order.orderId),
            _infoRow('Razorpay Order', _order.latestRazorpayOrderId ?? '-'),
            _infoRow('Razorpay Payment', _order.latestRazorpayPaymentId ?? '-'),
            _infoRow('Updated', formatDateTime(_order.updatedAt)),
            if (_order.refundId != null) ...[
              const Divider(height: 20),
              _infoRow('Refund ID', _order.refundId!),
              _infoRow('Refund Status', _order.refundStatus ?? 'pending'),
            ],
          ],
        ),
      ),
    );
  }

  Widget _buildActionButtons(bool isCaptured) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (!isCaptured)
          FilledButton.icon(
            onPressed: _isBusy ? null : _retryPayment,
            icon: const Icon(Icons.replay),
            label: const Text('Retry Payment (New Attempt)'),
          ),
        if (isCaptured && _order.refundId == null)
          OutlinedButton.icon(
            onPressed: _isBusy ? null : _requestRefund,
            icon: const Icon(Icons.currency_exchange),
            label: const Text('Request Sandbox Refund'),
          ),
        const SizedBox(height: 8),
        Row(
          children: [
            Expanded(
              child: OutlinedButton.icon(
                onPressed: _isBusy ? null : _refreshStatus,
                icon: const Icon(Icons.sync),
                label: const Text('Sync Status'),
              ),
            ),
            const SizedBox(width: 8),
            Expanded(
              child: OutlinedButton.icon(
                onPressed: _isBusy
                    ? null
                    : () {
                        Navigator.of(context).push(
                          MaterialPageRoute(
                            builder: (_) => TransactionHistoryScreen(
                              apiService: widget.apiService,
                            ),
                          ),
                        );
                      },
                icon: const Icon(Icons.history),
                label: const Text('History'),
              ),
            ),
          ],
        ),
      ],
    );
  }

  Widget _buildAttemptCard(PaymentAttemptItem attempt) {
    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      child: ListTile(
        leading: CircleAvatar(
          child: Text('#${attempt.attemptNumber}'),
        ),
        title: Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Text(attempt.razorpayOrderId, style: const TextStyle(fontSize: 13)),
            StatusBadge(status: attempt.status),
          ],
        ),
        subtitle: Padding(
          padding: const EdgeInsets.only(top: 6),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (attempt.razorpayPaymentId != null)
                Text('Payment ID: ${attempt.razorpayPaymentId}'),
              if (attempt.verificationSource != null)
                Text('Verified via: ${attempt.verificationSource}'),
              if (attempt.failureReason != null)
                Text(
                  'Reason: ${attempt.failureReason}',
                  style: TextStyle(color: Colors.red.shade700),
                ),
              Text('Time: ${formatDateTime(attempt.updatedAt)}'),
            ],
          ),
        ),
      ),
    );
  }

  Widget _infoRow(String label, String value) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 3),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: 130,
            child: Text(
              label,
              style: const TextStyle(
                fontWeight: FontWeight.w600,
                color: Colors.black54,
              ),
            ),
          ),
          Expanded(
            child: SelectableText(
              value,
              style: const TextStyle(fontWeight: FontWeight.w500),
            ),
          ),
        ],
      ),
    );
  }
}
