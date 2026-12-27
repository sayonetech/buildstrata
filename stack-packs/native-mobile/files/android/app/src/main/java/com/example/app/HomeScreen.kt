package com.example.app

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.produceState
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.example.app.api.ApiClient

/** The first screen: says whether the backend answers. */
@Composable
fun HomeScreen(api: ApiClient) {
    val up by produceState<Boolean?>(initialValue = null, api) { value = api.backendIsUp() }
    Scaffold { padding ->
        Column(
            modifier = Modifier.fillMaxSize().padding(padding).padding(24.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp, Alignment.CenterVertically),
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            Text("Home", style = MaterialTheme.typography.headlineSmall)
            Text(statusText(up))
            Text(api.baseUrl, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

fun statusText(up: Boolean?): String = when (up) {
    null -> "Checking the backend…"
    true -> "The backend is up"
    false -> "The backend cannot be reached"
}
