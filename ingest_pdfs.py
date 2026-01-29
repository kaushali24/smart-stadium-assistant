"""
PDF RAG Ingestion Script - Creates FAISS Vector Store from Knowledge Base PDFs

This script:
1. Loads all PDFs from knowledge_base/
2. Chunks documents intelligently
3. Generates embeddings using sentence-transformers
4. Creates a FAISS vector store for semantic search
5. Saves to vectorstore/ for reuse

Run once during setup, or when PDFs are updated.
"""

import os
from langchain_community.document_loaders import PyPDFLoader, DirectoryLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_community.vectorstores import FAISS

# Configuration
KNOWLEDGE_BASE_DIR = "knowledge_base"
VECTOR_STORE_PATH = "vectorstore/faiss_index"
CHUNK_SIZE = 500  # Characters per chunk
CHUNK_OVERLAP = 50  # Overlap to maintain context

def ingest_pdfs():
    """Ingest all PDFs and create vector store"""
    print("🔄 Starting PDF ingestion...")
    
    # Step 1: Load PDFs
    print(f"📂 Loading PDFs from {KNOWLEDGE_BASE_DIR}/")
    loader = DirectoryLoader(
        KNOWLEDGE_BASE_DIR,
        glob="**/*.pdf",
        loader_cls=PyPDFLoader,
        show_progress=True
    )
    documents = loader.load()
    print(f"✅ Loaded {len(documents)} pages from PDFs")
    
    # Step 2: Split into chunks
    print("✂️  Splitting documents into chunks...")
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        separators=["\n\n", "\n", " ", ""]
    )
    chunks = text_splitter.split_documents(documents)
    print(f"✅ Created {len(chunks)} chunks")
    
    # Step 3: Generate embeddings
    print("🧠 Generating embeddings (this may take a few minutes)...")
    embeddings = HuggingFaceEmbeddings(
        model_name="sentence-transformers/all-MiniLM-L6-v2",  # Fast & lightweight
        model_kwargs={'device': 'cpu'}
    )
    
    # Step 4: Create FAISS vector store
    print("💾 Creating FAISS vector store...")
    vectorstore = FAISS.from_documents(chunks, embeddings)
    
    # Step 5: Save to disk
    os.makedirs(os.path.dirname(VECTOR_STORE_PATH), exist_ok=True)
    vectorstore.save_local(VECTOR_STORE_PATH)
    print(f"✅ Vector store saved to {VECTOR_STORE_PATH}")
    
    # Verification
    print("\n🔍 Testing vector store...")
    test_query = "What is the minimum clear height for an indoor hall?"
    results = vectorstore.similarity_search(test_query, k=2)
    print(f"Test query: '{test_query}'")
    print(f"Top result: {results[0].page_content[:100]}...")
    print(f"Source: {results[0].metadata.get('source', 'Unknown')}")
    
    print("\n✅ PDF RAG ingestion complete!")
    return vectorstore

if __name__ == "__main__":
    ingest_pdfs()
