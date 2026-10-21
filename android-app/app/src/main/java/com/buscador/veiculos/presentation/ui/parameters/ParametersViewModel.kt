package com.buscador.veiculos.presentation.ui.parameters

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.buscador.veiculos.domain.model.SearchParameter
import com.buscador.veiculos.domain.usecase.GetParametersUseCase
import com.buscador.veiculos.domain.usecase.SaveParametersUseCase
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import javax.inject.Inject

@HiltViewModel
class ParametersViewModel @Inject constructor(
    private val getParametersUseCase: GetParametersUseCase,
    private val saveParametersUseCase: SaveParametersUseCase
) : ViewModel() {

    private val _parameters = MutableStateFlow<List<SearchParameter>>(emptyList())
    val parameters: StateFlow<List<SearchParameter>> = _parameters.asStateFlow()

    private val _isLoading = MutableStateFlow(false)
    val isLoading: StateFlow<Boolean> = _isLoading.asStateFlow()

    // Counter for generating unique temporary IDs for new unsaved parameters
    private var tempIdCounter = 0

    init {
        loadParameters()
    }

    private fun loadParameters() {
        viewModelScope.launch {
            try {
                getParametersUseCase().collect { params ->
                    _parameters.value = params
                    // Sync tempIdCounter to avoid conflicts
                    val maxId = params.maxOfOrNull { it.id } ?: 0
                    if (tempIdCounter <= maxId) {
                        tempIdCounter = maxId + 1
                    }
                }
            } catch (e: Exception) {
                println("DEBUG: Error loading parameters: ${e.message}")
                e.printStackTrace()
            }
        }
    }

    fun addParameter() {
        tempIdCounter--
        val newParameter = SearchParameter(
            id = tempIdCounter,  // Unique negative ID for new unsaved parameter
            marca = "",
            modelo = "",
            anoMin = null,
            anoMax = null,
            precoMin = null,
            precoMax = null,
            localizacao = ""
        )
        _parameters.value = _parameters.value + newParameter
        println("DEBUG: Added new parameter. Total parameters: ${_parameters.value.size}")
    }

    fun updateParameter(parameter: SearchParameter) {
        _parameters.value = _parameters.value.map {
            if (it.id == parameter.id) parameter else it
        }
        println("DEBUG: Updated parameter ${parameter.id}: ${parameter.modelo}")
    }

    fun deleteParameter(parameter: SearchParameter) {
        _parameters.value = _parameters.value.filter { it.id != parameter.id }
        println("DEBUG: Deleted parameter ${parameter.id}")
    }

    fun saveParameters() {
        viewModelScope.launch {
            _isLoading.value = true
            try {
                println("DEBUG: Saving ${_parameters.value.size} parameters")
                saveParametersUseCase(_parameters.value)
                println("DEBUG: Parameters saved successfully")
            } catch (e: Exception) {
                println("DEBUG: Error saving parameters: ${e.message}")
                e.printStackTrace()
            } finally {
                _isLoading.value = false
            }
        }
    }
}
