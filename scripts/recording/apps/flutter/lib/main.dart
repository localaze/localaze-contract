import 'package:flutter/material.dart';
import 'package:localaze/io.dart';
import 'package:localaze/localaze.dart' show matchLocale;
import 'package:localaze_flutter/localaze_flutter.dart';
import 'package:path_provider/path_provider.dart';

import 'home.dart';
import 'localaze.g.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final support = await getApplicationSupportDirectory();
  final controller = LocalazeController<Localaze>(
    initialLocale: deviceLocale(),
    supportedLocales: Localaze.supportedLocales,
    runtimeOf: (t) => t.runtime,
    create: (locale) => Localaze.forLocale(
      locale,
      LocalazeConfig(
        apiKey: 'demo-key',
        baseUrl: 'http://127.0.0.1:8791',
        applyImmediately: true,
        transport: LocalazeIoTransport(),
        storage: LocalazeFileStorage(cacheDirectory: '${support.path}/localaze'),
        onDiagnostic: (message, error) => debugPrint('localaze: $message'),
      ),
    ),
  );
  await controller.load();
  debugPrint('localaze: on ${controller.version}');
  watch(controller);

  runApp(
    LocalazeScope<Localaze>(
      controller: controller,
      child: const MaterialApp(debugShowCheckedModeBanner: false, home: Home()),
    ),
  );
}

/// Asks for a newer release every two seconds, for as long as the app runs.
Future<void> watch(LocalazeController<Localaze> controller) async {
  while (true) {
    await Future<void>.delayed(const Duration(seconds: 2));
    if ((await controller.update()).isApplied) {
      debugPrint('localaze: now on ${controller.version}');
    }
  }
}

/// The first of the device's languages that the release carries.
String deviceLocale() => matchLocale(
      [
        for (final locale in WidgetsBinding.instance.platformDispatcher.locales)
          locale.toLanguageTag(),
      ],
      Localaze.supportedLocales,
      Localaze.sourceLocale,
    );
