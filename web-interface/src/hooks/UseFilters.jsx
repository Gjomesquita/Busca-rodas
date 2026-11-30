import { useMemo } from 'react';

export const useFilters = (results, filters) => {
  return useMemo(() => {
    return results.filter(item => {
      // Filtro de busca
      if (filters.search && !item.titulo.toLowerCase().includes(filters.search.toLowerCase())) {
        return false;
      }

      // Filtro de site
      if (filters.site && item.fonte !== filters.site) {
        return false;
      }

      // Filtro de localização
      if (filters.location && !item.localizacao?.toLowerCase().includes(filters.location.toLowerCase())) {
        return false;
      }

      // Filtro de preço
      if (filters.minPrice && item.preco < Number(filters.minPrice)) {
        return false;
      }
      if (filters.maxPrice && item.preco > Number(filters.maxPrice)) {
        return false;
      }

      return true;
    }).sort((a, b) => {
      // Ordenação
      let aValue = a[filters.sortBy];
      let bValue = b[filters.sortBy];

      if (filters.sortBy === 'preco') {
        aValue = a.preco || 0;
        bValue = b.preco || 0;
      }

      if (typeof aValue === 'string') {
        aValue = aValue.toLowerCase();
        bValue = bValue.toLowerCase();
      }

      if (aValue < bValue) return filters.sortOrder === 'asc' ? -1 : 1;
      if (aValue > bValue) return filters.sortOrder === 'asc' ? 1 : -1;
      return 0;
    });
  }, [results, filters]);
};