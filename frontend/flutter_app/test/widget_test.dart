import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:muzifi_payment_app/main.dart';
import 'package:muzifi_payment_app/services/payment_api_service.dart';
import 'package:muzifi_payment_app/utils/formatters.dart';

void main() {
  test('formatInrFromPaise formats whole and fractional rupees', () {
    expect(formatInrFromPaise(49900), '₹499');
    expect(formatInrFromPaise(19950), '₹199.50');
  });

  testWidgets('HomePaymentScreen renders fetched products', (tester) async {
    final mockClient = MockClient((request) async {
      if (request.url.path == '/api/products') {
        return http.Response(
          jsonEncode([
            {
              'id': 'prod_muzifi_pro',
              'name': 'Muzifi Pro Annual',
              'description': '1-year plan',
              'amount_paise': 49900,
              'currency': 'INR',
              'is_active': true,
            }
          ]),
          200,
        );
      }
      return http.Response('{}', 404);
    });

    await tester.pumpWidget(
      MuzifiPaymentApp(
        apiService: PaymentApiService(
          client: mockClient,
          baseUrl: 'http://localhost:8000',
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Muzifi Pro Annual'), findsOneWidget);
    expect(find.text('Pay Now • ₹499'), findsOneWidget);
  });
}
