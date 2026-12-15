package com.vendor.billing.ui.components

import android.app.Activity
import android.content.Intent
import android.speech.RecognizerIntent
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.Send
import androidx.compose.material.icons.rounded.AutoAwesome
import androidx.compose.material.icons.rounded.Mic
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilledIconButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.vendor.billing.data.model.AssistantCommandResponse
import com.vendor.billing.ui.theme.LocalVendorColors

@Composable
fun AiAssistantDialog(
    shopName: String,
    languageCode: String,
    isBusy: Boolean,
    responses: List<AssistantCommandResponse>,
    onSendCommand: (String) -> Unit,
    onDismiss: () -> Unit
) {
    val vc = LocalVendorColors.current
    var draft by remember { mutableStateOf("") }

    val voiceLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.StartActivityForResult()
    ) { result ->
        if (result.resultCode == Activity.RESULT_OK) {
            val spoken = result.data
                ?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)
                ?.firstOrNull()
                ?.trim()
            if (!spoken.isNullOrBlank()) {
                draft = ""
                onSendCommand(spoken)
            }
        }
    }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Icon(
                    imageVector = Icons.Rounded.AutoAwesome,
                    contentDescription = null,
                    tint = MaterialTheme.colorScheme.primary
                )
                Column {
                    Text("Sanchay AI Assistant", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                    Text("Voice & text automation • $shopName", style = MaterialTheme.typography.labelSmall, color = vc.mutedText)
                }
            }
        },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                LazyColumn(
                    modifier = Modifier
                        .fillMaxWidth()
                        .heightIn(max = 260.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    if (responses.isEmpty()) {
                        item {
                            Card(
                                colors = CardDefaults.cardColors(containerColor = vc.cardBg),
                                shape = RoundedCornerShape(14.dp)
                            ) {
                                Text(
                                    text = "Tap the Mic and say instructions like \"Add 20 Matte Lipstick to stock\", \"Create bill for 2 Lipstick for Priya\", or \"Show today's daily analytics\".",
                                    style = MaterialTheme.typography.bodySmall,
                                    modifier = Modifier.padding(12.dp)
                                )
                            }
                        }
                    } else {
                        items(responses) { res ->
                            Card(
                                colors = CardDefaults.cardColors(containerColor = vc.cardBg),
                                shape = RoundedCornerShape(14.dp)
                            ) {
                                Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                    Text(
                                        text = res.reply,
                                        style = MaterialTheme.typography.bodySmall,
                                        color = if (res.success) MaterialTheme.colorScheme.onSurface else vc.danger,
                                        fontWeight = FontWeight.Medium
                                    )
                                    res.order?.let { ord ->
                                        Text(
                                            text = "${ord.invoiceNumber} • ${ord.totalAmount} (${ord.paymentMode})",
                                            style = MaterialTheme.typography.labelSmall,
                                            color = vc.success,
                                            fontWeight = FontWeight.Bold
                                        )
                                    }
                                }
                            }
                        }
                    }
                }

                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    listOf(
                        "Show today's daily analytics",
                        "Show low stock items",
                        "Help"
                    ).forEach { chip ->
                        AssistChip(
                            onClick = { onSendCommand(chip) },
                            label = { Text(chip, style = MaterialTheme.typography.labelSmall) }
                        )
                    }
                }

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    FilledIconButton(
                        onClick = {
                            val locale = when (languageCode.lowercase()) {
                                "hi" -> "hi-IN"
                                "mr" -> "mr-IN"
                                else -> "en-IN"
                            }
                            val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                                putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                                putExtra(RecognizerIntent.EXTRA_LANGUAGE, locale)
                                putExtra(RecognizerIntent.EXTRA_PROMPT, "Speak stock, bill, or analytics instruction")
                            }
                            runCatching { voiceLauncher.launch(intent) }
                        },
                        enabled = !isBusy
                    ) {
                        Icon(Icons.Rounded.Mic, contentDescription = "Speak Command")
                    }
                    OutlinedTextField(
                        value = draft,
                        onValueChange = { draft = it },
                        placeholder = { Text("Speak or type...") },
                        singleLine = true,
                        modifier = Modifier.weight(1f)
                    )
                    FilledIconButton(
                        onClick = {
                            val txt = draft.trim()
                            if (txt.isNotEmpty()) {
                                draft = ""
                                onSendCommand(txt)
                            }
                        },
                        enabled = draft.isNotBlank() && !isBusy
                    ) {
                        if (isBusy) {
                            CircularProgressIndicator(modifier = Modifier.size(16.dp), strokeWidth = 2.dp)
                        } else {
                            Icon(Icons.AutoMirrored.Rounded.Send, contentDescription = "Send Command")
                        }
                    }
                }
            }
        },
        confirmButton = {
            TextButton(onClick = onDismiss) { Text("Close") }
        }
    )
}
