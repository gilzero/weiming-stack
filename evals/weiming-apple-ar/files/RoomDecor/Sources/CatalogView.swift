// @file: CatalogView.swift
// @desc: product list with AR entry
import SwiftUI

struct Product: Identifiable, Hashable {
    let id: String
    let title: String
    let details: String
}

struct CatalogView: View {
    private let products = [
        Product(id: "vase", title: "Vase", details: "Stoneware, 32 cm"),
        Product(id: "lamp", title: "Lamp", details: "Brass, 45 cm"),
    ]

    var body: some View {
        List(products) { product in
            NavigationLink(product.title, value: product)
        }
        .navigationTitle("Decor")
        .navigationDestination(for: Product.self) { DecorARScreen(product: $0) }
    }
}
