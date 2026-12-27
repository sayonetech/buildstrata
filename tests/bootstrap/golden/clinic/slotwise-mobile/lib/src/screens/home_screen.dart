import 'package:material_ui/material_ui.dart';

import '../api/api_client.dart';

/// The first screen: says whether the backend answers.
class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key, required this.api});

  final ApiClient api;

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  late final Future<bool> _up = widget.api.backendIsUp();

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Home')),
      body: Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            FutureBuilder<bool>(
              future: _up,
              builder: (context, snapshot) => Text(switch (snapshot.data) {
                null => 'Checking the backend…',
                true => 'The backend is up',
                false => 'The backend cannot be reached',
              }),
            ),
            const SizedBox(height: 8),
            Text(widget.api.baseUrl),
          ],
        ),
      ),
    );
  }
}
