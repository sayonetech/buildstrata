/// What the first screen says about the backend.
public enum HomeStatus: Equatable, Sendable {
    case checking, up, down

    public init(up: Bool?) {
        switch up {
        case nil: self = .checking
        case true?: self = .up
        case false?: self = .down
        }
    }

    public var text: String {
        switch self {
        case .checking: "Checking the backend…"
        case .up: "The backend is up"
        case .down: "The backend cannot be reached"
        }
    }
}
