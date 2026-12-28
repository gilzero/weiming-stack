// @file: DecorARScreen.swift
// @desc: AR screen with info panel
import SwiftUI

struct DecorARScreen: View {
    let product: Product
    @State private var showsInfo = false
    @State private var placedCount = 0

    var body: some View {
        DecorARView(product: product, showsInfo: showsInfo, placedCount: $placedCount)
            .ignoresSafeArea()
            .overlay(alignment: .bottom) {
                VStack {
                    if showsInfo { Text(product.details).padding().background(.regularMaterial) }
                    HStack {
                        Button("Info") { showsInfo.toggle() }
                        Text("\(placedCount) placed")
                    }
                    .padding()
                }
            }
    }
}
