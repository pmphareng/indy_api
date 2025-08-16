from typing import Optional
import uuid


class DIDService:

    async def create_did(self, seed: Optional[str] = None, alias: Optional[str] = None) -> dict:
        """Generate DID and keypair"""
        if not seed:
            seed = str(uuid.uuid4()).replace('-', '')[:32]
        
        if not alias:
            alias = f"DID-{uuid.uuid4().hex[:8]}"
        
        return {
            "seed": seed,
            "alias": alias
        }
    
    async def store_credential(self, did: str, credential: dict) -> bool:
        """Store verifiable credential for DID"""
        try:
            await self.db.create_database(self.db.dbs["credentials"])
            cred_id = f"{did}_{credential.get('credential_id', uuid.uuid4().hex)}"
            
            await self.db.store_document(
                self.db.dbs["credentials"], 
                cred_id, 
                {
                    "did": did,
                    "credential": credential,
                    "created_at": str(uuid.uuid1().time)
                }
            )
            return True
        except Exception:
            return False
    
    async def get_credentials(self, did: str) -> list:
        """Retrieve credentials for DID"""
        try:
            await self.db.create_database(self.db.dbs["credentials"])
            docs = await self.db.get_documents_by_view(
                self.db.dbs["credentials"], 
                "by_did", 
                did
            )
            return [doc["value"] for doc in docs]
        except Exception:
            return []