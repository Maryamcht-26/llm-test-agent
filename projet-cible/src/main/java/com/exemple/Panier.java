package com.exemple;

import java.util.ArrayList;
import java.util.List;

public class Panier {
    private final List<Double> prix = new ArrayList<>();

    public void ajouter(double prixArticle) {
        if (prixArticle <= 0) {
            throw new IllegalArgumentException("Prix invalide");
        }
        prix.add(prixArticle);
    }

    public int nombreArticles() {
        return prix.size();
    }

    public double total() {
        double somme = 0;
        for (double p : prix) {
            somme += p;
        }
        if (somme >= 100) {
            return somme * 0.9;   // 10 % de remise dès 100 DH
        }
        return somme;
    }
}