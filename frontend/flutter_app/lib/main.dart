import 'package:flutter/material.dart';

import 'screens/home_payment_screen.dart';
import 'services/payment_api_service.dart';

void main() {
  runApp(MuzifiPaymentApp(apiService: PaymentApiService()));
}

class MuzifiPaymentApp extends StatelessWidget {
  const MuzifiPaymentApp({super.key, required this.apiService});

  final PaymentApiService apiService;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Muzifi Payment Gateway',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFF4F46E5)),
        useMaterial3: true,
      ),
      home: HomePaymentScreen(apiService: apiService),
    );
  }
}
