import 'dart:ui';

import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'app_languages.dart';

class LanguageCubit extends Cubit<Locale> {
  LanguageCubit() : super(_initialLocale());

  static const _prefsKey = 'app_language_code';

  static Locale _initialLocale() {
    final code = PlatformDispatcher.instance.locale.languageCode;
    final opt = findAppLanguageByCode(code);
    return opt?.locale ?? const Locale('en');
  }

  /// Call once after cubit is created.
  Future<void> loadFromPrefs() async {
    final prefs = await SharedPreferences.getInstance();
    final code = prefs.getString(_prefsKey);
    final opt = findAppLanguageByCode(code);
    if (opt != null) emit(opt.locale);
  }

  Future<void> setLanguage(Locale locale) async {
    // Persist by languageCode only to keep it stable.
    final code = locale.languageCode;
    final opt = findAppLanguageByCode(code);
    if (opt == null) return;

    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_prefsKey, opt.languageCode);
    emit(opt.locale);
  }
}

