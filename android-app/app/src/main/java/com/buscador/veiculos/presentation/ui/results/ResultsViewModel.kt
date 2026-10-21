package com.buscador.veiculos.presentation.ui.results

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.buscador.veiculos.domain.model.Vehicle
import com.buscador.veiculos.domain.usecase.ScrapeVehiclesUseCase
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import javax.inject.Inject

@HiltViewModel
class ResultsViewModel @Inject constructor(
    private val scrapeVehiclesUseCase: ScrapeVehiclesUseCase
) : ViewModel() {

    private val _vehicles = MutableStateFlow<List<Vehicle>>(emptyList())
    val vehicles: StateFlow<List<Vehicle>> = _vehicles.asStateFlow()

    private val _isLoading = MutableStateFlow(false)
    val isLoading: StateFlow<Boolean> = _isLoading.asStateFlow()

    private val _error = MutableStateFlow<String?>(null)
    val error: StateFlow<String?> = _error.asStateFlow()

    fun scrapeVehicles() {
        viewModelScope.launch {
            _isLoading.value = true
            _error.value = null

            val result = scrapeVehiclesUseCase()

            result.fold(
                onSuccess = { vehicleList ->
                    _vehicles.value = vehicleList
                    println("DEBUG: ResultsViewModel - ${vehicleList.size} vehicles loaded")
                },
                onFailure = { exception ->
                    _error.value = "Erro ao buscar veículos: ${exception.message}"
                    println("DEBUG: ResultsViewModel error: ${exception.message}")
                    exception.printStackTrace()
                }
            )

            _isLoading.value = false
        }
    }

    fun clearError() {
        _error.value = null
    }
}
