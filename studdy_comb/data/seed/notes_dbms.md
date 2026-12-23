# DBMS - Normalization and Transactions

## Why normalize
Normalization reduces redundancy and avoids three anomalies. Insertion anomaly: cannot add a fact without an unrelated one. Update anomaly: one change needs many row updates. Deletion anomaly: deleting a row removes another fact by accident.

## Keys
A functional dependency X -> Y means X determines Y. A super key uniquely identifies a row; a candidate key is a minimal super key; the primary key is the chosen candidate key.

## Normal forms
1NF: atomic values, no repeating groups. 2NF: 1NF and no partial dependency on part of a composite key. 3NF: 2NF and no transitive dependency between non-key attributes. BCNF: for every dependency X -> Y, X is a super key. Decomposition should be lossless and ideally dependency-preserving. Read-heavy systems sometimes denormalize on purpose for speed.

## ACID
Atomicity: all or nothing (undo logs). Consistency: valid state to valid state. Isolation: transactions do not see each other's partial work. Durability: committed data survives crashes (write-ahead logging).

## Isolation levels
Problems: dirty read, non-repeatable read, phantom read. Levels from weakest to strongest: Read Uncommitted, Read Committed, Repeatable Read, Serializable. Serializable prevents all three but allows the least concurrency.

## Indexes
Indexes speed up reads but cost storage and slow writes. B+ tree indexes support range queries; hash indexes are fast for exact matches only.
