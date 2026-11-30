/**
 * Formata preço em Reais (R$)
 */
export const formatPrice = (price) => {
  if (!price && price !== 0) return 'Preço não informado';
  
  return new Intl.NumberFormat('pt-BR', {
    style: 'currency',
    currency: 'BRL'
  }).format(price);
};

/**
 * Formata data para formato brasileiro
 */
export const formatDate = (dateString) => {
  if (!dateString) return 'Data não informada';
  
  try {
    // Tenta parsear vários formatos de data
    let date;
    
    if (typeof dateString === 'string') {
      // Para formatos como "24/09 - 09:00"
      if (dateString.includes('/')) {
        const [datePart, timePart] = dateString.split(' - ');
        const [day, month] = datePart.split('/');
        const currentYear = new Date().getFullYear();
        date = new Date(`${currentYear}-${month}-${day}T${timePart}:00`);
      } else {
        date = new Date(dateString);
      }
    } else {
      date = new Date(dateString);
    }
    
    if (isNaN(date.getTime())) {
      return dateString; // Retorna original se não for uma data válida
    }
    
    return new Intl.DateTimeFormat('pt-BR', {
      day: '2-digit',
      month: '2-digit',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit'
    }).format(date);
  } catch {
    return dateString;
  }
};

/**
 * Formata quilometragem
 */
export const formatKm = (km) => {
  if (!km) return 'KM não informada';
  
  // Extrai números do texto
  const numbers = km.replace(/\D/g, '');
  if (!numbers) return km;
  
  return `${parseInt(numbers).toLocaleString('pt-BR')} km`;
};

/**
 * Trunca texto muito longo
 */
export const truncateText = (text, maxLength = 50) => {
  if (!text) return '';
  if (text.length <= maxLength) return text;
  
  return text.substring(0, maxLength) + '...';
};

/**
 * Extrai ano do título ou descrição
 */
export const extractYear = (text) => {
  if (!text) return null;
  
  const yearMatch = text.match(/(19|20)\d{2}/);
  return yearMatch ? yearMatch[0] : null;
};

/**
 * Ordena resultados por diferentes critérios
 */
export const sortResults = (results, sortBy, sortOrder = 'asc') => {
  return [...results].sort((a, b) => {
    let aValue = a[sortBy];
    let bValue = b[sortBy];
    
    // Tratamento especial para preço
    if (sortBy === 'preco') {
      aValue = a.preco || 0;
      bValue = b.preco || 0;
    }
    
    // Tratamento especial para data
    if (sortBy === 'data_leilao') {
      // Parse 'dd/MM/yyyy' format manually
      
      aValue = parseDateBR(a.data_leilao);
      bValue = parseDateBR(b.data_leilao);
    }
    
    // Para strings, converter para minúsculo
    if (typeof aValue === 'string') {
      aValue = aValue.toLowerCase();
      bValue = bValue.toLowerCase();
    }
    
    // Para valores nulos/undefined
    if (aValue == null) aValue = sortOrder === 'asc' ? Infinity : -Infinity;
    if (bValue == null) bValue = sortOrder === 'asc' ? Infinity : -Infinity;
    
    if (aValue < bValue) return sortOrder === 'asc' ? -1 : 1;
    if (aValue > bValue) return sortOrder === 'asc' ? 1 : -1;
    return 0;
  });
};

export const filterAndSortResults = (results, filters) => {
  let filtered = filterResults(results, filters);
  let sorted = sortResults(filtered, filters.sortBy, filters.sortOrder);
  return sorted;
};

/**
 * Filtra resultados baseado nos critérios
 */
export const filterResults = (results, filters) => {
  return results.filter(item => {
    // Filtro de busca
    if (filters.search) {
      const searchTerm = filters.search.toLowerCase();
      const matchesTitle = item.titulo?.toLowerCase().includes(searchTerm);
      const matchesDetails = JSON.stringify(item.detalhes).toLowerCase().includes(searchTerm);
      const matchesLocation = item.localizacao?.toLowerCase().includes(searchTerm);
      
      if (!matchesTitle && !matchesDetails && !matchesLocation) {
        return false;
      }
    }
    
    // Filtro de site
    if (filters.site && item.site !== filters.site) {
      return false;
    }
    
    // Filtro de localização
    if (filters.location && !item.localizacao?.toLowerCase().includes(filters.location.toLowerCase())) {
      return false;
    }
    
    // Filtro de preço mínimo
    if (filters.minPrice && (item.preco || 0) < Number(filters.minPrice)) {
      return false;
    }
    
    // Filtro de preço máximo
    if (filters.maxPrice && (item.preco || 0) > Number(filters.maxPrice)) {
      return false;
    }
    
    return true;
  });

};

  export const parseDateBR = (str) => {
    str = str.replace(/[^\d/]/g, '');
    console.log('parseDateBR', str)
    if (!str) return 0;
    const [day, month, year] = str.split('/');
    if (!day || !month || !year) return 0;
    console.log('Parsed date:', `${year.substring(0, 4)}-${month}-${day}`)
    return new Date(`${year.substring(0, 4)}-${month}-${day}`).getTime();
  };