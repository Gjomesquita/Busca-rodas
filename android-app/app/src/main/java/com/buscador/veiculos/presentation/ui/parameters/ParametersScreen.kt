package com.buscador.veiculos.presentation.ui.parameters

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import com.buscador.veiculos.R
import com.buscador.veiculos.domain.model.SearchParameter

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ParametersScreen(
    viewModel: ParametersViewModel = hiltViewModel()
) {
    val parameters by viewModel.parameters.collectAsState()
    val isLoading by viewModel.isLoading.collectAsState()
    
    Card(
        modifier = Modifier
            .fillMaxWidth()
            .padding(16.dp)
    ) {
        Column(
            modifier = Modifier.padding(16.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = stringResource(R.string.parameters_title),
                    style = MaterialTheme.typography.headlineSmall
                )
                
                Row {
                    Button(
                        onClick = { 
                            println("DEBUG: Add parameter button clicked")
                            viewModel.addParameter() 
                        },
                        modifier = Modifier.padding(end = 8.dp)
                    ) {
                        Text(stringResource(R.string.add_parameter))
                    }
                    
                    Button(
                        onClick = { 
                            println("DEBUG: Save parameters button clicked")
                            viewModel.saveParameters() 
                        },
                        enabled = !isLoading
                    ) {
                        Text(if (isLoading) stringResource(R.string.loading) else stringResource(R.string.save))
                    }
                }
            }
            
            if (parameters.isEmpty()) {
                Box(
                    modifier = Modifier.fillMaxWidth(),
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        text = "Nenhum parâmetro definido",
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            } else {
                LazyColumn(
                    verticalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    items(parameters) { parameter ->
                        ParameterCard(
                            parameter = parameter,
                            onUpdate = { viewModel.updateParameter(it) },
                            onDelete = { viewModel.deleteParameter(it) }
                        )
                    }
                }
            }
        }
    }
}

@Composable
fun ParameterCard(
    parameter: SearchParameter,
    onUpdate: (SearchParameter) -> Unit,
    onDelete: (SearchParameter) -> Unit
) {
    Card(
        modifier = Modifier.fillMaxWidth()
    ) {
        Column(
            modifier = Modifier.padding(16.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = "Parâmetro ${parameter.id + 1}",
                    style = MaterialTheme.typography.titleMedium
                )
                
                TextButton(
                    onClick = { onDelete(parameter) }
                ) {
                    Text(stringResource(R.string.remove))
                }
            }
            
            Spacer(modifier = Modifier.height(8.dp))
            
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                OutlinedTextField(
                    value = parameter.marca,
                    onValueChange = { 
                        println("DEBUG: Updating marca for parameter ${parameter.id}: $it")
                        onUpdate(parameter.copy(marca = it)) 
                    },
                    label = { Text(stringResource(R.string.brand)) },
                    modifier = Modifier.weight(1f)
                )
                
                OutlinedTextField(
                    value = parameter.modelo,
                    onValueChange = { onUpdate(parameter.copy(modelo = it)) },
                    label = { Text(stringResource(R.string.model)) },
                    modifier = Modifier.weight(1f)
                )
            }
            
            Spacer(modifier = Modifier.height(8.dp))
            
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                OutlinedTextField(
                    value = parameter.anoMin?.toString() ?: "",
                    onValueChange = { 
                        val value = it.toIntOrNull()
                        onUpdate(parameter.copy(anoMin = value))
                    },
                    label = { Text(stringResource(R.string.year_min)) },
                    modifier = Modifier.weight(1f)
                )
                
                OutlinedTextField(
                    value = parameter.anoMax?.toString() ?: "",
                    onValueChange = { 
                        val value = it.toIntOrNull()
                        onUpdate(parameter.copy(anoMax = value))
                    },
                    label = { Text(stringResource(R.string.year_max)) },
                    modifier = Modifier.weight(1f)
                )
            }
            
            Spacer(modifier = Modifier.height(8.dp))
            
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                OutlinedTextField(
                    value = parameter.precoMin?.toString() ?: "",
                    onValueChange = { 
                        val value = it.toIntOrNull()
                        onUpdate(parameter.copy(precoMin = value))
                    },
                    label = { Text(stringResource(R.string.price_min)) },
                    modifier = Modifier.weight(1f)
                )
                
                OutlinedTextField(
                    value = parameter.precoMax?.toString() ?: "",
                    onValueChange = { 
                        val value = it.toIntOrNull()
                        onUpdate(parameter.copy(precoMax = value))
                    },
                    label = { Text(stringResource(R.string.price_max)) },
                    modifier = Modifier.weight(1f)
                )
            }
            
            Spacer(modifier = Modifier.height(8.dp))
            
            OutlinedTextField(
                value = parameter.localizacao,
                onValueChange = { onUpdate(parameter.copy(localizacao = it)) },
                label = { Text(stringResource(R.string.location)) },
                modifier = Modifier.fillMaxWidth()
            )
        }
    }
}
