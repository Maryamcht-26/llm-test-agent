package com.exemple;

public class Calculatrice {

    public int diviser(int a, int b) {
        if (b == 0) {
            throw new IllegalArgumentException("Division par zéro");
        }
        return a / b;
    }

    public double moyenne(int[] notes) {
        if (notes == null || notes.length == 0) {
            throw new IllegalArgumentException("Aucune note");
        }
        int somme = 0;
        for (int note : notes) {
            somme += note;
        }
        return (double) somme / notes.length;
    }

    public String mention(double note) {
        if (note < 0 || note > 20) {
            throw new IllegalArgumentException("Note invalide");
        }
        if (note >= 16) return "Très bien";
        if (note >= 14) return "Bien";
        if (note >= 12) return "Assez bien";
        if (note >= 10) return "Passable";
        return "Insuffisant";
    }
}