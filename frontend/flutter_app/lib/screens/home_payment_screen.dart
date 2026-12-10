import 'package:flutter/material.dart';

import '../models/payment_models.dart';
import '../services/payment_api_service.dart';
import '../services/razorpay_checkout_controller.dart';
import '../utils/formatters.dart';
import 'payment_result_screen.dart';
import 'transaction_history_screen.dart';

/// Muzifi storefront screen displaying backend-validated plans and Pay Now flow.
class HomePaymentScreen extends StatefulWidget {
  const HomePaymentScreen({super.key, required this.apiService});

  final PaymentApiService apiService;

  @override
  State<HomePaymentScreen> createState() => _HomePaymentScreenState();
}

class _HomePaymentScreenState extends State<HomePaymentScreen> {
  final _formKey = GlobalKey<FormState>();
  final _nameController = TextEditingController(text: 'Vaibhav Jagtap');
  final _emailController = TextEditingController(text: 'vaibhav@example.com');
  final _phoneController = TextEditingController(text: '9876543210');

  late final MuzifiCheckoutController _checkoutController;
  List<ProductItem> _products = const [];
  ProductItem? _selectedProduct;
  bool _loadingProducts = true;
  String? _loadError;
  bool _isBusy = false;
  String? _busyMessage;

  @override
  void initState() {
    super.initState();
    _checkoutController = MuzifiCheckoutController(
      apiService: widget.apiService,
      onBusyChanged: (busy, message) {
        if (!mounted) return;
        setState(() {
          _isBusy = busy;
          _busyMessage = message;
        });
      },
      onCompleted: (orderStatus) {
        if (!mounted) return;
        Navigator.of(context).push(
          MaterialPageRoute(
            builder: (_) => PaymentResultScreen(
              initialOrder: orderStatus,
              apiService: widget.apiService,
            ),
          ),
        );
      },
      onError: (msg) {
        if (!mounted) return;
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(msg), backgroundColor: Colors.red.shade700),
        );
      },
    );
    _fetchProducts();
  }

  @override
  void dispose() {
    _checkoutController.dispose();
    _nameController.dispose();
    _emailController.dispose();
    _phoneController.dispose();
    super.dispose();
  }

  Future<void> _fetchProducts() async {
    setState(() {
      _loadingProducts = true;
      _loadError = null;
    });
    try {
      final products = await widget.apiService.fetchProducts();
      if (!mounted) return;
      setState(() {
        _products = products;
        _selectedProduct = products.isNotEmpty ? products.first : null;
        _loadingProducts = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _loadError = e.toString();
        _loadingProducts = false;
      });
    }
  }

  Future<void> _startPayment() async {
    final selected = _selectedProduct;
    if (selected == null) return;
    if (!(_formKey.currentState?.validate() ?? false)) return;

    setState(() {
      _isBusy = true;
      _busyMessage = 'Creating secure server order...';
    });

    try {
      final createdOrder = await widget.apiService.createOrder(
        productId: selected.id,
        customerName: _nameController.text.trim(),
        customerEmail: _emailController.text.trim(),
        customerPhone: _phoneController.text.trim(),
        expectedAmountPaise: selected.amountPaise,
      );
      if (!mounted) return;
      setState(() {
        _isBusy = false;
        _busyMessage = null;
      });
      _checkoutController.openCheckout(createdOrder);
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _isBusy = false;
        _busyMessage = null;
      });
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('Order creation failed: $e'),
          backgroundColor: Colors.red.shade700,
        ),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Muzifi Payment POC'),
        actions: [
          IconButton(
            tooltip: 'Transaction History',
            icon: const Icon(Icons.history),
            onPressed: () {
              Navigator.of(context).push(
                MaterialPageRoute(
                  builder: (_) => TransactionHistoryScreen(
                    apiService: widget.apiService,
                  ),
                ),
              );
            },
          ),
        ],
      ),
      body: Stack(
        children: [
          _buildBody(),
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
                        Text(_busyMessage ?? 'Please wait...'),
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

  Widget _buildBody() {
    if (_loadingProducts) {
      return const Center(child: CircularProgressIndicator());
    }
    if (_loadError != null) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.cloud_off, size: 48, color: Colors.redAccent),
              const SizedBox(height: 12),
              Text(
                'Could not connect to FastAPI backend:\n$_loadError',
                textAlign: TextAlign.center,
              ),
              const SizedBox(height: 16),
              FilledButton.icon(
                onPressed: _fetchProducts,
                icon: const Icon(Icons.refresh),
                label: const Text('Retry Connection'),
              ),
            ],
          ),
        ),
      );
    }

    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Text(
          'Select Muzifi Plan',
          style: Theme.of(context).textTheme.titleMedium?.copyWith(
                fontWeight: FontWeight.bold,
              ),
        ),
        const SizedBox(height: 8),
        ..._products.map(_buildProductCard),
        const SizedBox(height: 16),
        Text(
          'Customer Details (Prefill)',
          style: Theme.of(context).textTheme.titleMedium?.copyWith(
                fontWeight: FontWeight.bold,
              ),
        ),
        const SizedBox(height: 8),
        Form(
          key: _formKey,
          child: Column(
            children: [
              TextFormField(
                controller: _nameController,
                decoration: const InputDecoration(
                  labelText: 'Full Name',
                  border: OutlineInputBorder(),
                ),
                validator: (val) =>
                    (val == null || val.trim().length < 2) ? 'Enter name' : null,
              ),
              const SizedBox(height: 12),
              TextFormField(
                controller: _emailController,
                keyboardType: TextInputType.emailAddress,
                decoration: const InputDecoration(
                  labelText: 'Email',
                  border: OutlineInputBorder(),
                ),
                validator: (val) => (val == null || !val.contains('@'))
                    ? 'Enter valid email'
                    : null,
              ),
              const SizedBox(height: 12),
              TextFormField(
                controller: _phoneController,
                keyboardType: TextInputType.phone,
                decoration: const InputDecoration(
                  labelText: 'Phone (10 digits)',
                  border: OutlineInputBorder(),
                ),
                validator: (val) => (val == null || val.trim().length < 10)
                    ? 'Enter 10-digit phone'
                    : null,
              ),
            ],
          ),
        ),
        const SizedBox(height: 20),
        if (_selectedProduct != null)
          FilledButton.icon(
            style: FilledButton.styleFrom(
              padding: const EdgeInsets.symmetric(vertical: 16),
            ),
            onPressed: _isBusy ? null : _startPayment,
            icon: const Icon(Icons.lock),
            label: Text(
              'Pay Now • ${formatInrFromPaise(_selectedProduct!.amountPaise)}',
              style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
            ),
          ),
      ],
    );
  }

  Widget _buildProductCard(ProductItem product) {
    final isSelected = _selectedProduct?.id == product.id;
    final colorScheme = Theme.of(context).colorScheme;
    return Card(
      color: isSelected ? colorScheme.primaryContainer.withAlpha(110) : null,
      margin: const EdgeInsets.only(bottom: 10),
      child: ListTile(
        onTap: () {
          setState(() {
            _selectedProduct = product;
          });
        },
        leading: Icon(
          isSelected ? Icons.radio_button_checked : Icons.radio_button_off,
          color: isSelected ? colorScheme.primary : Colors.grey,
        ),
        title: Text(
          product.name,
          style: const TextStyle(fontWeight: FontWeight.bold),
        ),
        subtitle:
            product.description != null ? Text(product.description!) : null,
        trailing: Text(
          formatInrFromPaise(product.amountPaise),
          style: TextStyle(
            fontWeight: FontWeight.w800,
            fontSize: 16,
            color: colorScheme.primary,
          ),
        ),
      ),
    );
  }
}
