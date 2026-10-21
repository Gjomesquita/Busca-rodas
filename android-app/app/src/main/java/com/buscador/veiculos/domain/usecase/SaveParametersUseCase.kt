package com.buscador.veiculos.domain.usecase

import com.buscador.veiculos.data.repository.VehicleRepository
import com.buscador.veiculos.domain.model.SearchParameter
import javax.inject.Inject

class SaveParametersUseCase @Inject constructor(
    private val vehicleRepository: VehicleRepository
) {
    suspend operator fun invoke(parameters: List<SearchParameter>) {
        vehicleRepository.saveSearchParameters(parameters)
    }
}
