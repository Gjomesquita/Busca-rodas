import React from 'react';

const VehicleCard = ({ item }) => {
  const formatPrice = (price) => {
    return new Intl.NumberFormat('pt-BR', {
      style: 'currency',
      currency: 'BRL'
    }).format(price);
  };

  return (
    <div className="vehicle-card">
      <div className="card-image">
        <img 
          src={item.imagem} 
          alt={item.titulo}
          referrerPolicy="no-referrer"
          onError={(e) => {}}
        />
        <span className="card-site-badge">{item.site.toUpperCase()}</span>
      </div>

      <div className="card-content">
        <h3 className="card-title" title={item.titulo}>
          {item.titulo}
        </h3>

        <div className="card-price">
          {formatPrice(item.preco)}
        </div>

        <div className="card-location">
          📍 {item.localizacao || 'Localização não informada'}
        </div>

        {item.detalhes && Object.keys(item.detalhes).length > 0 && (
          <div className="card-details">
            {item.detalhes.km && <span>🚗 {item.detalhes.km}</span>}
            {item.detalhes.ano && <span>📅 {item.detalhes.ano}</span>}
            {item.detalhes.motor && <span>⚙️ {item.detalhes.motor}</span>}
          </div>
        )}

        {item.data_leilao != null && (
          <div className="card-auction-date">
            ⏰ Leilão: {item.data_leilao}
          </div>
        )}
      </div>

      <div className="card-actions">
        <a 
          href={item.link} 
          target="_blank" 
          rel="noopener noreferrer"
          className="card-button"
        >
          🔗 Ver Oferta
        </a>
      </div>
    </div>
  );
};

export default VehicleCard;