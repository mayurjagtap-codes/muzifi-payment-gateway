import 'package:flutter/material.dart';

/// Color-coded status pill for CREATED, PENDING, CAPTURED, FAILED, and CANCELLED.
class StatusBadge extends StatelessWidget {
  const StatusBadge({super.key, required this.status});

  final String status;

  @override
  Widget build(BuildContext context) {
    final normalized = status.toUpperCase();
    final (Color bg, Color fg, IconData icon) = switch (normalized) {
      'CAPTURED' => (
          const Color(0xFFE8F5E9),
          const Color(0xFF1B5E20),
          Icons.check_circle,
        ),
      'FAILED' => (
          const Color(0xFFFFEBEE),
          const Color(0xFFB71C1C),
          Icons.error,
        ),
      'CANCELLED' => (
          const Color(0xFFECEFF1),
          const Color(0xFF37474F),
          Icons.cancel,
        ),
      'PENDING' => (
          const Color(0xFFFFF8E1),
          const Color(0xFFE65100),
          Icons.hourglass_top,
        ),
      _ => (
          const Color(0xFFE3F2FD),
          const Color(0xFF0D47A1),
          Icons.receipt_long,
        ),
    };

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(20),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 14, color: fg),
          const SizedBox(width: 5),
          Text(
            normalized,
            style: TextStyle(
              color: fg,
              fontWeight: FontWeight.w700,
              fontSize: 12,
              letterSpacing: 0.4,
            ),
          ),
        ],
      ),
    );
  }
}
