/// Formatting helpers for INR currency and readable timestamps.
String formatInrFromPaise(int amountPaise) {
  final double rupees = amountPaise / 100.0;
  if (amountPaise % 100 == 0) {
    return '₹${rupees.toStringAsFixed(0)}';
  }
  return '₹${rupees.toStringAsFixed(2)}';
}

String formatDateTime(DateTime dt) {
  final local = dt.toLocal();
  String two(int n) => n.toString().padLeft(2, '0');
  return '${local.year}-${two(local.month)}-${two(local.day)} '
      '${two(local.hour)}:${two(local.minute)}:${two(local.second)}';
}
