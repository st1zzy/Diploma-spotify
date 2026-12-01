import 'package:dio/dio.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import '../../core/constants/api_constants.dart';
import '../api/api_client.dart';
import '../models/user_model.dart';

class AuthRepository {
  final ApiClient _apiClient;
  final FlutterSecureStorage _storage;

  AuthRepository(this._apiClient, this._storage);

  Future<UserModel> register(String email, String username, String password) async {
    final tokenData = await _apiClient.register(email, username, password);
    final token = TokenModel.fromJson(tokenData);
    await _saveTokens(token);
    try {
      return await getMe();
    } catch (_) {
      await logout();
      rethrow;
    }
  }

  Future<UserModel> login(String email, String password) async {
    final tokenData = await _apiClient.login(email, password);
    final token = TokenModel.fromJson(tokenData);
    await _saveTokens(token);
    try {
      return await getMe();
    } catch (_) {
      await logout();
      rethrow;
    }
  }

  /// Retries on transient gateway/network errors so login/register survive brief 502 bursts.
  Future<UserModel> getMe({int maxAttempts = 3}) async {
    Object? lastError;
    for (var attempt = 1; attempt <= maxAttempts; attempt++) {
      try {
        final data = await _apiClient.getMe();
        return UserModel.fromJson(data);
      } catch (e) {
        lastError = e;
        if (e is DioException &&
            _isTransientFailure(e) &&
            attempt < maxAttempts) {
          await Future<void>.delayed(Duration(milliseconds: 400 * attempt));
          continue;
        }
        rethrow;
      }
    }
    throw lastError ?? Exception('getMe failed');
  }

  static bool _isTransientFailure(DioException e) {
    final code = e.response?.statusCode;
    if (code == 502 || code == 503 || code == 504) return true;
    switch (e.type) {
      case DioExceptionType.connectionTimeout:
      case DioExceptionType.sendTimeout:
      case DioExceptionType.receiveTimeout:
      case DioExceptionType.connectionError:
        return true;
      default:
        return false;
    }
  }

  Future<UserModel> uploadAvatar(List<int> imageBytes, String filename) async {
    final data = await _apiClient.uploadAvatar(imageBytes, filename);
    return UserModel.fromJson(data);
  }

  Future<bool> isLoggedIn() async {
    final token = await _storage.read(key: StorageKeys.accessToken);
    return token != null;
  }

  Future<void> logout() async {
    await _storage.delete(key: StorageKeys.accessToken);
    await _storage.delete(key: StorageKeys.refreshToken);
    await _storage.delete(key: StorageKeys.userId);
  }

  Future<void> _saveTokens(TokenModel token) async {
    await _storage.write(key: StorageKeys.accessToken, value: token.accessToken);
    await _storage.write(key: StorageKeys.refreshToken, value: token.refreshToken);
  }
}
