import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:equatable/equatable.dart';
import 'package:dio/dio.dart';
import '../../../data/models/user_model.dart';
import '../../../data/repositories/auth_repository.dart';

// Events
abstract class AuthEvent extends Equatable {
  @override
  List<Object?> get props => [];
}

class AuthCheckRequested extends AuthEvent {}

class AuthLoginRequested extends AuthEvent {
  final String email;
  final String password;

  AuthLoginRequested({required this.email, required this.password});

  @override
  List<Object?> get props => [email, password];
}

class AuthRegisterRequested extends AuthEvent {
  final String email;
  final String username;
  final String password;

  AuthRegisterRequested({
    required this.email,
    required this.username,
    required this.password,
  });

  @override
  List<Object?> get props => [email, username, password];
}

class AuthLogoutRequested extends AuthEvent {}

// States
abstract class AuthState extends Equatable {
  @override
  List<Object?> get props => [];
}

class AuthInitial extends AuthState {}

class AuthLoading extends AuthState {}

class AuthAuthenticated extends AuthState {
  final UserModel user;

  AuthAuthenticated(this.user);

  @override
  List<Object?> get props => [user.id];
}

class AuthUnauthenticated extends AuthState {}

class AuthError extends AuthState {
  final String message;

  AuthError(this.message);

  @override
  List<Object?> get props => [message];
}

// Bloc
class AuthBloc extends Bloc<AuthEvent, AuthState> {
  final AuthRepository _authRepository;

  AuthBloc(this._authRepository) : super(AuthInitial()) {
    on<AuthCheckRequested>(_onCheckRequested);
    on<AuthLoginRequested>(_onLoginRequested);
    on<AuthRegisterRequested>(_onRegisterRequested);
    on<AuthLogoutRequested>(_onLogoutRequested);
  }

  Future<void> _onCheckRequested(AuthCheckRequested event, Emitter<AuthState> emit) async {
    emit(AuthLoading());
    try {
      final isLoggedIn = await _authRepository.isLoggedIn();
      if (isLoggedIn) {
        final user = await _authRepository.getMe();
        emit(AuthAuthenticated(user));
      } else {
        emit(AuthUnauthenticated());
      }
    } catch (e) {
      emit(AuthUnauthenticated());
    }
  }

  Future<void> _onLoginRequested(AuthLoginRequested event, Emitter<AuthState> emit) async {
    emit(AuthLoading());
    try {
      final user = await _authRepository.login(event.email, event.password);
      emit(AuthAuthenticated(user));
    } catch (e) {
      emit(AuthError(_extractErrorMessage(e)));
    }
  }

  Future<void> _onRegisterRequested(AuthRegisterRequested event, Emitter<AuthState> emit) async {
    emit(AuthLoading());
    try {
      final user = await _authRepository.register(event.email, event.username, event.password);
      emit(AuthAuthenticated(user));
    } catch (e) {
      emit(AuthError(_extractErrorMessage(e)));
    }
  }

  Future<void> _onLogoutRequested(AuthLogoutRequested event, Emitter<AuthState> emit) async {
    await _authRepository.logout();
    emit(AuthUnauthenticated());
  }

  String _extractErrorMessage(dynamic error) {
    if (error is! DioException) {
      return error.toString();
    }
    final e = error;
    switch (e.type) {
      case DioExceptionType.connectionTimeout:
      case DioExceptionType.sendTimeout:
      case DioExceptionType.receiveTimeout:
        return 'Connection timed out. Check your network.';
      case DioExceptionType.connectionError:
        return 'Cannot reach the server. Check internet, VPN, or API URL (API_BASE_URL).';
      case DioExceptionType.badCertificate:
        return 'Secure connection failed (SSL certificate).';
      case DioExceptionType.cancel:
        return 'Request was cancelled.';
      default:
        break;
    }

    final status = e.response?.statusCode;
    if (status != null) {
      if (status == 401) return 'Invalid email or password.';
      if (status == 403) {
        return _detailFromResponse(e.response?.data) ?? 'Account is inactive or access denied.';
      }
      if (status == 409) return 'Email or username already taken.';
      if (status == 422) {
        return _detailFromResponse(e.response?.data) ?? 'Invalid request. Check your input.';
      }
      if (status == 502 || status == 503 || status == 504) {
        return 'Server is unavailable (error $status). The API may be down — try again later.';
      }
      if (status >= 500) {
        return 'Server error ($status). Try again later.';
      }
      if (status == 400) {
        return _detailFromResponse(e.response?.data) ?? 'Invalid request. Check your input.';
      }
    }

    final detail = _detailFromResponse(e.response?.data);
    if (detail != null) return detail;

    final msg = e.message ?? e.toString();
    if (msg.contains('400')) return 'Invalid request. Check your input.';
    if (msg.contains('401')) return 'Invalid email or password.';
    if (msg.contains('409')) return 'Email or username already taken.';
    return 'Something went wrong. Try again.';
  }

  /// FastAPI may return `detail` as string, or a list of validation errors.
  String? _detailFromResponse(dynamic data) {
    if (data == null) return null;
    if (data is Map && data.containsKey('detail')) {
      final detail = data['detail'];
      if (detail is String) return detail;
      if (detail is List) {
        final parts = <String>[];
        for (final item in detail) {
          if (item is Map && item['msg'] != null) {
            parts.add(item['msg'].toString());
          } else {
            parts.add(item.toString());
          }
        }
        if (parts.isNotEmpty) return parts.join(' ');
      }
      return detail?.toString();
    }
    if (data is String) {
      final s = data.trim();
      if (s.isEmpty || s.startsWith('<!') || s.length > 500) return null;
      return s;
    }
    return null;
  }
}
