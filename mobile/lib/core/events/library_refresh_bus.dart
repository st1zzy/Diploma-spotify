import 'package:flutter/foundation.dart';

class LibraryRefreshBus {
  final ValueNotifier<int> pulse = ValueNotifier<int>(0);

  void notify() {
    pulse.value = pulse.value + 1;
  }
}
