package org.mensetsu.app.features.auth

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.mensetsu.app.core.network.NetworkManager
import org.mensetsu.app.core.network.userFacingErrorMessage
import org.mensetsu.app.core.tags.AppTestTags
import org.mensetsu.app.core.theme.NotebookLabel
import org.mensetsu.app.core.theme.NotebookRule
import org.mensetsu.app.core.theme.NotebookSectionHeader
import org.mensetsu.app.core.theme.StatusTone
import org.mensetsu.app.core.theme.notebookRule
import org.mensetsu.app.core.theme.notebookTeal
import org.mensetsu.app.core.theme.statusColors
import org.mensetsu.contracts.infrastructure.ClientException
import org.mensetsu.contracts.models.Login2faRequestDto
import org.mensetsu.contracts.models.LoginRequestDto
import org.mensetsu.contracts.models.RegisterRequestDto
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Settings

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AuthScreen(
    networkManager: NetworkManager,
    onAuthSuccess: () -> Unit,
    onChangeServer: () -> Unit = {},
    initialError: String? = null
) {
    var email by rememberSaveable { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var name by rememberSaveable { mutableStateOf("") }
    var isRegisterTab by rememberSaveable { mutableStateOf(false) }

    var isLoading by remember { mutableStateOf(false) }
    var errorMessage by remember(initialError) { mutableStateOf(initialError) }

    var show2faDialog by remember { mutableStateOf(false) }
    var temp2faToken by remember { mutableStateOf("") }
    var code2fa by remember { mutableStateOf("") }

    val coroutineScope = rememberCoroutineScope()

    fun submit() {
        if (isLoading) return
        errorMessage = null
        isLoading = true
        coroutineScope.launch {
            try {
                if (isRegisterTab) {
                    val response = withContext(Dispatchers.IO) {
                        networkManager.getAuthApi().register(
                            RegisterRequestDto(
                                email = email.trim(),
                                password = password,
                                name = name.trim()
                            )
                        )
                    }
                    networkManager.setAccessToken(response.accessToken)
                    networkManager.saveRefreshToken(response.refreshToken)
                    isLoading = false
                    onAuthSuccess()
                } else {
                    val response = withContext(Dispatchers.IO) {
                        networkManager.getAuthApi().login(
                            LoginRequestDto(
                                email = email.trim(),
                                password = password
                            )
                        )
                    }
                    val tempToken = response.tempToken
                    if (response.requires2fa == true && !tempToken.isNullOrBlank()) {
                        temp2faToken = tempToken
                        show2faDialog = true
                        isLoading = false
                    } else {
                        networkManager.setAccessToken(response.accessToken)
                        networkManager.saveRefreshToken(response.refreshToken)
                        isLoading = false
                        onAuthSuccess()
                    }
                }
            } catch (e: Exception) {
                isLoading = false
                errorMessage = authErrorMessage(e, registering = isRegisterTab)
            }
        }
    }

    Scaffold(
        modifier = Modifier.testTag(AppTestTags.AUTH_SCREEN),
        topBar = {
            TopAppBar(
                title = { Text("Mensetsu Interview Studio") },
                actions = {
                    IconButton(
                        onClick = onChangeServer,
                        modifier = Modifier.testTag(AppTestTags.BUTTON_SETTINGS)
                    ) {
                        Icon(Icons.Default.Settings, contentDescription = "Server settings")
                    }
                }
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
                    .widthIn(max = 480.dp)
            ) {
                NotebookLabel(
                    text = "FIELD NOTE / ACCESS",
                    color = notebookTeal()
                )
                Spacer(modifier = Modifier.height(8.dp))
                Text(
                    text = if (isRegisterTab) "Create new account" else "Welcome back",
                    style = MaterialTheme.typography.headlineLarge,
                    fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.semantics { heading() }
                )
                Spacer(modifier = Modifier.height(4.dp))
                Text(
                    text = "Autonomous technical interview intelligence & practice",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )

                Spacer(modifier = Modifier.height(20.dp))

                TabRow(
                    selectedTabIndex = if (isRegisterTab) 1 else 0,
                    modifier = Modifier.fillMaxWidth(),
                    containerColor = MaterialTheme.colorScheme.surface,
                    contentColor = MaterialTheme.colorScheme.primary
                ) {
                    Tab(
                        selected = !isRegisterTab,
                        onClick = {
                            isRegisterTab = false
                            errorMessage = null
                        },
                        text = { Text("Log in") },
                        modifier = Modifier.testTag(AppTestTags.AUTH_TAB_LOGIN)
                    )
                    Tab(
                        selected = isRegisterTab,
                        onClick = {
                            isRegisterTab = true
                            errorMessage = null
                        },
                        text = { Text("Register") },
                        modifier = Modifier.testTag(AppTestTags.AUTH_TAB_REGISTER)
                    )
                }

                Spacer(modifier = Modifier.height(16.dp))

                Surface(
                    modifier = Modifier.fillMaxWidth(),
                    shape = MaterialTheme.shapes.extraSmall,
                    color = MaterialTheme.colorScheme.surface,
                    border = BorderStroke(1.dp, notebookRule())
                ) {
                    Column(modifier = Modifier.padding(16.dp)) {
                        NotebookSectionHeader(
                            index = if (isRegisterTab) "02" else "01",
                            title = if (isRegisterTab) "New account" else "Credentials",
                            meta = "REQUIRED"
                        )
                        Spacer(modifier = Modifier.height(8.dp))
                        NotebookRule()
                        Spacer(modifier = Modifier.height(14.dp))

                        if (errorMessage != null) {
                            AuthErrorCallout(
                                message = errorMessage ?: "",
                                sessionExpired = errorMessage == "Your session expired. Sign in again."
                            )
                            Spacer(modifier = Modifier.height(14.dp))
                        }

                        if (isRegisterTab) {
                            OutlinedTextField(
                                value = name,
                                onValueChange = { name = it },
                                label = { Text("Full name") },
                                singleLine = true,
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .testTag(AppTestTags.AUTH_INPUT_NAME)
                            )
                            Spacer(modifier = Modifier.height(12.dp))
                        }

                        OutlinedTextField(
                            value = email,
                            onValueChange = { email = it },
                            label = { Text("Email address") },
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email),
                            singleLine = true,
                            modifier = Modifier
                                .fillMaxWidth()
                                .testTag(AppTestTags.AUTH_INPUT_EMAIL)
                        )

                        Spacer(modifier = Modifier.height(12.dp))

                        OutlinedTextField(
                            value = password,
                            onValueChange = { password = it },
                            label = { Text("Password") },
                            visualTransformation = PasswordVisualTransformation(),
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                            singleLine = true,
                            modifier = Modifier
                                .fillMaxWidth()
                                .testTag(AppTestTags.AUTH_INPUT_PASSWORD)
                        )

                        Spacer(modifier = Modifier.height(20.dp))

                        Button(
                            onClick = { submit() },
                            enabled = !isLoading && email.isNotBlank() && password.isNotBlank() &&
                                (!isRegisterTab || name.isNotBlank()),
                            modifier = Modifier
                                .fillMaxWidth()
                                .heightIn(min = 50.dp)
                                .testTag(AppTestTags.AUTH_BUTTON_SUBMIT)
                        ) {
                            if (isLoading) {
                                Row(
                                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    CircularProgressIndicator(
                                        modifier = Modifier.size(18.dp),
                                        strokeWidth = 2.dp,
                                        color = MaterialTheme.colorScheme.onPrimary
                                    )
                                    Text(if (isRegisterTab) "Creating account…" else "Signing in…")
                                }
                            } else {
                                Text(if (isRegisterTab) "Create account" else "Sign in")
                            }
                        }

                        if (isRegisterTab) {
                            Spacer(modifier = Modifier.height(10.dp))
                            NotebookLabel(
                                text = "Password requirements are checked by the server.",
                                color = MaterialTheme.colorScheme.onSurfaceVariant
                            )
                        }
                    }
                }

                Spacer(modifier = Modifier.height(16.dp))
                Text(
                    text = "Connection: ${networkManager.getBaseUrl() ?: "not configured"}",
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
        }
    }

    if (show2faDialog) {
        AlertDialog(
            onDismissRequest = {
                show2faDialog = false
                code2fa = ""
            },
            title = { Text("Two-factor authentication") },
            text = {
                Column {
                    NotebookLabel(text = "SECOND FACTOR / TOTP", color = notebookTeal())
                    Spacer(modifier = Modifier.height(8.dp))
                    Text("Enter the 6-digit TOTP verification code from your authenticator app.")
                    Spacer(modifier = Modifier.height(16.dp))
                    OutlinedTextField(
                        value = code2fa,
                        onValueChange = { code2fa = it },
                        label = { Text("2FA code") },
                        singleLine = true,
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                        modifier = Modifier
                            .fillMaxWidth()
                            .testTag(AppTestTags.INPUT_2FA_CODE)
                    )
                }
            },
            confirmButton = {
                Button(
                    onClick = {
                        isLoading = true
                        show2faDialog = false
                        coroutineScope.launch {
                            try {
                                val response = withContext(Dispatchers.IO) {
                                    networkManager.getAuthApi().login2fa(
                                        Login2faRequestDto(
                                            code = code2fa.trim(),
                                            tempToken = temp2faToken
                                        )
                                    )
                                }
                                networkManager.setAccessToken(response.accessToken)
                                networkManager.saveRefreshToken(response.refreshToken)
                                isLoading = false
                                onAuthSuccess()
                            } catch (e: Exception) {
                                isLoading = false
                                errorMessage = if (e is ClientException && e.statusCode == 401) {
                                    "That verification code is invalid or has expired."
                                } else {
                                    userFacingErrorMessage(e)
                                }
                            }
                        }
                    },
                    enabled = code2fa.length >= 6,
                    modifier = Modifier.testTag(AppTestTags.BUTTON_2FA_VERIFY)
                ) {
                    Text("Verify")
                }
            },
            dismissButton = {
                TextButton(onClick = { show2faDialog = false }) {
                    Text("Cancel")
                }
            },
            modifier = Modifier.testTag(AppTestTags.DIALOG_2FA)
        )
    }
}

@Composable
private fun AuthErrorCallout(
    message: String,
    sessionExpired: Boolean
) {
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
            NotebookLabel(
                text = if (sessionExpired) "ACCESS / SESSION EXPIRED" else "ACCESS / SIGN-IN PROBLEM",
                color = colors.content
            )
            Spacer(modifier = Modifier.height(4.dp))
            Text(
                text = message,
                style = MaterialTheme.typography.bodyMedium,
                modifier = Modifier.testTag(AppTestTags.AUTH_ERROR_TEXT)
            )
        }
    }
}

private fun authErrorMessage(error: Throwable, registering: Boolean): String {
    return when {
        error is ClientException && error.statusCode == 401 ->
            "Incorrect email or password."
        error is ClientException && error.statusCode == 409 && registering ->
            "An account with that email already exists."
        error is ClientException && error.statusCode == 422 ->
            "Check the email and password format."
        else -> userFacingErrorMessage(error)
    }
}
