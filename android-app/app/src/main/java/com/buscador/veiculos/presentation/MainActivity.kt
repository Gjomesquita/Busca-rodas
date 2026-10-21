package com.buscador.veiculos.presentation

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.res.stringResource
import androidx.hilt.navigation.compose.hiltViewModel
import com.buscador.veiculos.R
import com.buscador.veiculos.presentation.ui.parameters.ParametersScreen
import com.buscador.veiculos.presentation.ui.results.ResultsScreen
import com.buscador.veiculos.presentation.ui.results.ResultsViewModel
import dagger.hilt.android.AndroidEntryPoint

@AndroidEntryPoint
class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            MaterialTheme {
                BuscadorApp()
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun BuscadorApp() {
    // Single instance shared between top bar button and ResultsScreen
    val resultsViewModel: ResultsViewModel = hiltViewModel()
    val isLoading by resultsViewModel.isLoading.collectAsState()

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(stringResource(R.string.app_name)) },
                actions = {
                    Button(
                        onClick = { resultsViewModel.scrapeVehicles() },
                        enabled = !isLoading
                    ) {
                        Text(stringResource(R.string.search_now))
                    }
                }
            )
        }
    ) { paddingValues ->
        LazyColumn(
            modifier = Modifier
                .fillMaxSize()
                .padding(paddingValues),
            verticalArrangement = Arrangement.spacedBy(16.dp)
        ) {
            item {
                ParametersScreen()
            }

            item {
                // Pass the shared ViewModel instead of creating a new one
                ResultsScreen(viewModel = resultsViewModel)
            }
        }
    }
}
