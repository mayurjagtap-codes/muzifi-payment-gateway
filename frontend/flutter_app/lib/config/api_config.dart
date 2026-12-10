/// Backend API configuration for Android Emulator and physical devices.
class ApiConfig {
  ApiConfig._();

  /// Defaults to 10.0.2.2:8000 (Android Emulator's alias for host localhost:8000).
  /// For a physical Android phone over Wi-Fi, pass:
  /// `flutter run --dart-define=API_BASE_URL=http://<YOUR_PC_IP>:8000`
  static const String baseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'http://10.0.2.2:8000',
  );
}
