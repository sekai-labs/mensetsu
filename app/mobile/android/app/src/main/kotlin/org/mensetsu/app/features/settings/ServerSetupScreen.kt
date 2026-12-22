package org.mensetsu.app.features.settings

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import org.mensetsu.app.core.network.EndpointValidator
import org.mensetsu.app.core.network.NetworkManager
import org.mensetsu.app.core.tags.AppTestTags
import org.mensetsu.app.core.theme.NotebookLabel
import org.mensetsu.app.core.theme.NotebookRule
import org.mensetsu.app.core.theme.NotebookSectionHeader
import org.mensetsu.app.core.theme.StatusTone
import org.mensetsu.app.core.theme.notebookRule
import org.mensetsu.app.core.theme.notebookTeal
import org.mensetsu.app.core.theme.statusColors

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ServerSetupScreen(
    networkManager: NetworkManager,
    onEndpointSaved: () -> Unit
) {
    var urlInput by remember { mutableStateOf(networkManager.getBaseUrl()) }
    var errorMessage by remember { mutableStateOf<String?>(null) }

    fun submit() {
        errorMessage = null
        when (val result = EndpointValidator.validate(urlInput)) {
            is EndpointValidator.ValidationResult.Valid -> {
                networkManager.setBaseUrl(result.normalizedUrl)
                onEndpointSaved()
            }
            is EndpointValidator.ValidationResult.Invalid -> {
                errorMessage = result.reason
            }
        }
    }

    Scaffold(
        modifier = Modifier.testTag(AppTestTags.SERVER_SETUP_SCREEN),
        topBar = {
            TopAppBar(
                title = { Text("Connect to server") }
            )
        }
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp, vertical = 24.dp),
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .widthIn(max = 560.dp)
            ) {
                NotebookLabel(
                    text = "FIELD NOTE / SERVER",
                    color = notebookTeal()
                )
                Spacer(modifier = Modifier.height(8.dp))
                Text(
                    text = "Self-hosted API setup",
                    style = MaterialTheme.typography.headlineLarge,
                    fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.semantics { heading() }
                )
                Spacer(modifier = Modifier.height(4.dp))
                Text(
                    text = "Enter your Rust API server base URL. Remote servers must use HTTPS. " +
                        "Plain HTTP is only permitted for localhost development.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )

                Spacer(modifier = Modifier.height(20.dp))

                Surface(
                    modifier = Modifier.fillMaxWidth(),
                    shape = MaterialTheme.shapes.extraSmall,
                    color = MaterialTheme.colorScheme.surface,
                    border = BorderStroke(1.dp, notebookRule())
                ) {
                    Column(modifier = Modifier.padding(16.dp)) {
                        NotebookSectionHeader(
                            index = "01",
                            title = "Endpoint",
                            meta = "HTTPS REQUIRED"
                        )
                        Spacer(modifier = Modifier.height(8.dp))
                        NotebookRule()
                        Spacer(modifier = Modifier.height(14.dp))

                        if (errorMessage != null) {
                            EndpointErrorCallout(message = errorMessage ?: "")
                            Spacer(modifier = Modifier.height(14.dp))
                        }

                        OutlinedTextField(
                            value = urlInput,
                            onValueChange = {
                                urlInput = it
                                if (errorMessage != null) errorMessage = null
                            },
                            label = { Text("Server base URL") },
                            placeholder = { Text("https://api.example.com") },
                            singleLine = true,
                            isError = errorMessage != null,
                            keyboardOptions = KeyboardOptions(
                                keyboardType = KeyboardType.Uri,
                                imeAction = ImeAction.Done
                            ),
                            keyboardActions = KeyboardActions(
                                onDone = { submit() }
                            ),
                            modifier = Modifier
                                .fillMaxWidth()
                                .testTag(AppTestTags.INPUT_SERVER_URL)
                        )

                        Spacer(modifier = Modifier.height(8.dp))
                        NotebookLabel(
                            text = "VALIDATED LOCALLY · NO CONNECTION TEST IS SENT",
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )

                        Spacer(modifier = Modifier.height(18.dp))

                        Button(
                            onClick = { submit() },
                            modifier = Modifier
                                .fillMaxWidth()
                                .heightIn(min = 50.dp)
                                .testTag(AppTestTags.BUTTON_SAVE_SERVER_URL)
                        ) {
                            Text("Connect")
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun EndpointErrorCallout(message: String) {
    val colors = statusColors(StatusTone.Failed)
    Surface(
        modifier = Modifier
            .fillMaxWidth()
            .semantics { liveRegion = LiveRegionMode.Polite },
        color = colors.container,
        contentColor = colors.content,
        shape = MaterialTheme.shapes.extraSmall
    ) {
        Column(modifier = Modifier.padding(12.dp)) {
            NotebookLabel(text = "ENDPOINT / INVALID URL", color = colors.content)
            Spacer(modifier = Modifier.height(4.dp))
            Text(
                text = message,
                style = MaterialTheme.typography.bodyMedium,
                modifier = Modifier.testTag(AppTestTags.SERVER_URL_ERROR_MESSAGE)
            )
        }
    }
}
