package com.buscador.veiculos.domain.model

import androidx.room.Entity
import androidx.room.PrimaryKey

@Entity(tableName = "vehicles")
data class Vehicle(
    @PrimaryKey val id: String,
    val titulo: String,
    val preco: Double,
    val localizacao: String,
    val site: String,
    val modelo: String,
    val link: String,
    val imagem: String,
    val detalhes: String, // JSON string
    val dataLeilao: String?,
    val scrapedAt: Long = System.currentTimeMillis()
)

