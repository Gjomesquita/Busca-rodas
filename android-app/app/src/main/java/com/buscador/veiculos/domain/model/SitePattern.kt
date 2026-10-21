package com.buscador.veiculos.domain.model

data class SitePattern(
    val baseUrl: String,
    val searchUrl: String,
    val selectors: Map<String, String>,
    val variablesTemplate: String,
    val queryTemplate: String,
    val detailFields: Map<String, List<String>>? = null,
    val fallbackStrategies: Map<String, List<Map<String, String>>>? = null
)

