package com.buscador.veiculos.domain.model

import androidx.room.Entity
import androidx.room.PrimaryKey

@Entity(tableName = "search_parameters")
data class SearchParameter(
    @PrimaryKey(autoGenerate = true) val id: Int = 0,
    val marca: String,
    val modelo: String,
    val anoMin: Int?,
    val anoMax: Int?,
    val precoMin: Int?,
    val precoMax: Int?,
    val localizacao: String
)
