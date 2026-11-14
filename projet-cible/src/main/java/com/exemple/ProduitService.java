package com.exemple;


public class ProduitService {
    private final ProduitRepository repository;

    public ProduitService(ProduitRepository repository) {
        this.repository = repository;
    }

    public Produit trouver(Long id) {
        return repository.findById(id)
                .orElseThrow(() -> new IllegalArgumentException("Produit introuvable : " + id));
    }

    public Produit retirerDuStock(Long id, int quantite) {
        if (quantite <= 0) {
            throw new IllegalArgumentException("Quantité invalide");
        }
        Produit p = trouver(id);
        if (p.stock() < quantite) {
            throw new IllegalStateException("Stock insuffisant");
        }
        return repository.save(new Produit(p.id(), p.nom(), p.prix(), p.stock() - quantite));
    }

    public double valeurDuStock() {
        double total = 0;
        for (Produit p : repository.findAll()) {
            total += p.prix() * p.stock();
        }
        return total;
    }
}
