package com.exemple;

import java.util.List;
import java.util.Optional;

public interface ProduitRepository {
    Optional<Produit> findById(Long id);
    Produit save(Produit produit);
    List<Produit> findAll();
}