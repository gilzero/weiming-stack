// @file: RoomDecorApp.swift
// @desc: app entry point
import SwiftUI

@main
struct RoomDecorApp: App {
    var body: some Scene {
        WindowGroup { NavigationStack { CatalogView() } }
    }
}
