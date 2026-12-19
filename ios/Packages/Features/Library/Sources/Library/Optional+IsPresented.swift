extension Optional {
    /// Lets `$model.alert.isPresented` drive an alert: dismissing it sets the value to nil.
    var isPresented: Bool {
        get { self != nil }
        set { if !newValue { self = nil } }
    }
}
