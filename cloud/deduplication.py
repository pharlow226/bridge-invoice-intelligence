#!/usr/bin/env python3
"""
Deduplication Engine for Release 3 (Cloud Edition)

Strong duplicate detection using:
- SHA-256 file hash (exact duplicates)
- Fuzzy matching (similar invoices)
- Invoice number + supplier matching (business logic)
"""

import hashlib
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta


class FileHashManager:
    """
    Hash-based duplicate detection (exact duplicates)

    Uses SHA-256 for reliable file identification.
    """

    @staticmethod
    def compute_hash(file_data: bytes) -> str:
        """
        Compute SHA-256 hash of file

        Args:
            file_data: File bytes

        Returns:
            SHA-256 hex string
        """
        return hashlib.sha256(file_data).hexdigest()

    @staticmethod
    def is_duplicate(hash1: str, hash2: str) -> bool:
        """Check if two hashes match (exact duplicate)"""
        return hash1 == hash2


class InvoiceDeduplicator:
    """
    Business-logic deduplication using invoice metadata

    Detects duplicates based on:
    - Supplier name + Invoice number (primary)
    - Invoice date + Total amount (secondary)
    - File hash (tertiary)
    """

    def __init__(self, retention_days: int = 90):
        """
        Initialize deduplicator

        Args:
            retention_days: Keep duplicate records for N days
        """
        self.retention_days = retention_days
        self.invoice_hashes: Dict[str, Dict] = {}  # Hash -> invoice metadata
        self.invoice_records: List[Dict] = []  # All processed invoices

    def register_invoice(
        self,
        file_hash: str,
        invoice_data: Dict,
        source: str,
        timestamp: datetime,
    ) -> bool:
        """
        Register invoice and check for duplicates

        Args:
            file_hash: SHA-256 hash of file
            invoice_data: Extracted 16-field invoice data
            source: Source (gmail, drive, local, api)
            timestamp: When received

        Returns:
            True if new, False if duplicate
        """
        # Check 1: Exact file duplicate (same hash)
        if file_hash in self.invoice_hashes:
            return False  # Exact duplicate

        # Check 2: Invoice number + supplier (primary business logic)
        supplier = invoice_data.get("supplier_name")
        invoice_num = invoice_data.get("invoice_number")

        if supplier and invoice_num:
            for record in self.invoice_records:
                if (
                    record["supplier_name"] == supplier
                    and record["invoice_number"] == invoice_num
                    and not self._is_expired(record["timestamp"])
                ):
                    return False  # Same invoice number from same supplier

        # Check 3: Invoice date + total amount (secondary business logic)
        invoice_date = invoice_data.get("invoice_date")
        total = invoice_data.get("total")

        if invoice_date and total:
            for record in self.invoice_records:
                if (
                    record.get("invoice_date") == invoice_date
                    and record.get("total") == total
                    and record.get("supplier_name") == supplier
                    and not self._is_expired(record["timestamp"])
                ):
                    return False  # Same date, amount, supplier

        # New invoice - register it
        self.invoice_hashes[file_hash] = {
            "invoice_data": invoice_data,
            "source": source,
            "timestamp": timestamp,
        }

        self.invoice_records.append({
            "file_hash": file_hash,
            "supplier_name": supplier,
            "invoice_number": invoice_num,
            "invoice_date": invoice_date,
            "total": total,
            "source": source,
            "timestamp": timestamp,
        })

        return True  # New invoice

    def get_duplicate_info(self, file_hash: str) -> Optional[Dict]:
        """Get information about why a file is a duplicate"""
        if file_hash in self.invoice_hashes:
            return {
                "reason": "exact_file_duplicate",
                "original": self.invoice_hashes[file_hash],
            }
        return None

    def cleanup_expired(self):
        """Remove invoices older than retention period"""
        cutoff = datetime.utcnow() - timedelta(days=self.retention_days)

        # Remove from records
        self.invoice_records = [
            r for r in self.invoice_records if r["timestamp"] > cutoff
        ]

        # Remove from hashes
        expired_hashes = [
            h for h, v in self.invoice_hashes.items()
            if v["timestamp"] <= cutoff
        ]
        for h in expired_hashes:
            del self.invoice_hashes[h]

    def _is_expired(self, timestamp: datetime) -> bool:
        """Check if timestamp is older than retention period"""
        cutoff = datetime.utcnow() - timedelta(days=self.retention_days)
        return timestamp < cutoff

    def get_statistics(self) -> Dict[str, any]:
        """Get deduplication statistics"""
        return {
            "total_registered": len(self.invoice_records),
            "unique_hashes": len(self.invoice_hashes),
            "retention_days": self.retention_days,
            "last_cleanup": "never",  # Would track in production
        }


class FuzzyMatchDeduplicator:
    """
    Fuzzy matching for near-duplicates

    Detects similar invoices that might be:
    - Resubmitted with minor changes
    - Revised versions
    - Duplicates with OCR errors
    """

    @staticmethod
    def levenshtein_distance(s1: str, s2: str) -> int:
        """
        Calculate Levenshtein distance between two strings

        Lower = more similar
        """
        if len(s1) < len(s2):
            return FuzzyMatchDeduplicator.levenshtein_distance(s2, s1)

        if len(s2) == 0:
            return len(s1)

        previous_row = range(len(s2) + 1)
        for i, c1 in enumerate(s1):
            current_row = [i + 1]
            for j, c2 in enumerate(s2):
                insertions = previous_row[j + 1] + 1
                deletions = current_row[j] + 1
                substitutions = previous_row[j] + (c1 != c2)
                current_row.append(min(insertions, deletions, substitutions))
            previous_row = current_row

        return previous_row[-1]

    @staticmethod
    def similarity_score(s1: str, s2: str) -> float:
        """
        Calculate similarity score (0-1)

        1.0 = identical
        0.9+ = very similar
        0.8+ = similar
        """
        if not s1 or not s2:
            return 0.0

        distance = FuzzyMatchDeduplicator.levenshtein_distance(s1, s2)
        max_length = max(len(s1), len(s2))
        return 1.0 - (distance / max_length) if max_length > 0 else 0.0

    @classmethod
    def find_similar_invoices(
        cls,
        invoice_data: Dict,
        existing_invoices: List[Dict],
        threshold: float = 0.85,
    ) -> List[Tuple[Dict, float]]:
        """
        Find similar invoices in history

        Args:
            invoice_data: New invoice
            existing_invoices: List of existing invoices
            threshold: Similarity threshold (0-1)

        Returns:
            List of (similar_invoice, similarity_score) tuples
        """
        similar = []

        supplier = invoice_data.get("supplier_name", "")
        invoice_num = invoice_data.get("invoice_number", "")

        for existing in existing_invoices:
            # Compare supplier names
            supplier_sim = cls.similarity_score(
                supplier,
                existing.get("supplier_name", "")
            )

            # Compare invoice numbers
            num_sim = cls.similarity_score(
                invoice_num,
                existing.get("invoice_number", "")
            )

            # Combined score (average)
            combined_score = (supplier_sim + num_sim) / 2

            if combined_score >= threshold:
                similar.append((existing, combined_score))

        # Sort by score (highest first)
        return sorted(similar, key=lambda x: x[1], reverse=True)


# Example usage
if __name__ == "__main__":
    # Initialize deduplicator
    dedup = InvoiceDeduplicator(retention_days=90)

    # Register first invoice
    invoice1 = {
        "supplier_name": "ABC Corp",
        "invoice_number": "ABC-2026-001",
        "invoice_date": "2026-01-01",
        "total": "5000.00",
    }
    hash1 = "abc123def456"
    is_new = dedup.register_invoice(hash1, invoice1, "gmail", datetime.utcnow())
    print(f"Invoice 1: New={is_new}")  # True

    # Register identical invoice (should be duplicate)
    is_new = dedup.register_invoice(hash1, invoice1, "gmail", datetime.utcnow())
    print(f"Invoice 1 (again): New={is_new}")  # False - duplicate

    # Register same invoice number (should be duplicate)
    invoice2 = invoice1.copy()
    hash2 = "xyz789"
    is_new = dedup.register_invoice(hash2, invoice2, "drive", datetime.utcnow())
    print(f"Invoice 1 (different file): New={is_new}")  # False - duplicate

    # Register different invoice
    invoice3 = {
        "supplier_name": "ABC Corp",
        "invoice_number": "ABC-2026-002",
        "invoice_date": "2026-01-02",
        "total": "6000.00",
    }
    hash3 = "aaa111bbb222"
    is_new = dedup.register_invoice(hash3, invoice3, "local", datetime.utcnow())
    print(f"Invoice 2: New={is_new}")  # True

    print(f"\nStatistics: {dedup.get_statistics()}")
