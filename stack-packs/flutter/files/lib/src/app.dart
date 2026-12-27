import 'package:material_ui/material_ui.dart';

import 'api/api_client.dart';
import 'screens/home_screen.dart';

class App extends StatelessWidget {
  const App({super.key, required this.api});

  final ApiClient api;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'App',
      theme: ThemeData(colorSchemeSeed: Colors.indigo),
      home: HomeScreen(api: api),
    );
  }
}
