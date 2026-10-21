package com.buscador.veiculos.domain.usecase

import com.buscador.veiculos.data.repository.VehicleRepository
import kotlinx.coroutines.flow.Flow
import javax.inject.Inject

class GetParametersUseCase @Inject constructor(
    private val vehicleRepository: VehicleRepository
) {
    operator fun invoke(): Flow<List<com.buscador.veiculos.domain.model.SearchParameter>> {
        return vehicleRepository.getAllSearchParameters()
    }
}

