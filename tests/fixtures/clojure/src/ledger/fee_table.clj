(ns ledger.fee-table)
(defn- tax [x] (+ x 2))
(defn charge [x] (tax x))
(defn floor-price [] 9)
