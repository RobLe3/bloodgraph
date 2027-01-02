(require '[ledger.cart :as cart] '[ledger.fee-table :as fees])
(def calls (atom []))
(defn traced [tag f] (fn [& args] (swap! calls conj tag) (apply f args)))
(with-redefs-fn {#'fees/charge (traced :charge fees/charge)
                 #'fees/floor-price (traced :floor fees/floor-price)
                 #'ledger.fee-table/tax (traced :tax @#'ledger.fee-table/tax)
                 #'cart/subtotal (traced :subtotal cart/subtotal)}
  (fn []
    (doseq [f [cart/quote-total #(cart/quote-total (constantly 4)) cart/pair cart/shadow cart/quiet]]
      (reset! calls [])
      (prn (f) @calls))))
