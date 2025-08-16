// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

/**
 * Simple Payment Gateway with KYC verification via ChainVerify
 * Integrates with Indy-based identity verification
 */
contract PaymentGateway {
    address public owner;
    address public chainVerifyOracle;
    
    // KYC verification mapping: DID -> verification status
    mapping(string => bool) public verifiedDIDs;
    mapping(string => uint256) public kycLimits; // DID -> max transaction limit
    mapping(address => string) public userDIDs; // Ethereum address -> DID mapping
    
    event PaymentProcessed(
        address indexed from,
        address indexed to,
        uint256 amount,
        string senderDID
    );
    
    event KYCVerificationUpdated(string did, bool verified, uint256 limit);
    
    modifier onlyOwner() {
        require(msg.sender == owner, "Only owner can execute");
        _;
    }
    
    modifier requiresKYC(uint256 amount, string memory senderDID) {
        require(verifiedDIDs[senderDID], "KYC verification required");
        require(amount <= kycLimits[senderDID], "Amount exceeds KYC limit");
        _;
    }
    
    constructor() {
        owner = msg.sender;
    }
    
    /**
     * Update KYC verification status (called by ChainVerify oracle)
     */
    function updateKYCStatus(
        string memory did,
        bool verified,
        uint256 maxLimit
    ) external onlyOwner {
        verifiedDIDs[did] = verified;
        kycLimits[did] = maxLimit;
        
        emit KYCVerificationUpdated(did, verified, maxLimit);
    }
    
    /**
     * Link Ethereum address to DID
     */
    function linkDID(string memory did) external {
        userDIDs[msg.sender] = did;
    }
    
    /**
     * Process payment with KYC verification
     */
    function processPayment(
        address payable to,
        string memory senderDID
    ) external payable requiresKYC(msg.value, senderDID) {
        require(msg.value > 0, "Payment amount must be greater than 0");
        require(to != address(0), "Invalid recipient address");
        
        // Verify sender linked to DID
        require(
            keccak256(bytes(userDIDs[msg.sender])) == keccak256(bytes(senderDID)),
            "DID not linked to sender address"
        );
        
        // Process payment
        to.transfer(msg.value);
        
        emit PaymentProcessed(msg.sender, to, msg.value, senderDID);
    }
    
    /**
     * Check if DID is verified and get limits
     */
    function getKYCStatus(string memory did) 
        external 
        view 
        returns (bool verified, uint256 limit) 
    {
        return (verifiedDIDs[did], kycLimits[did]);
    }
    
    /**
     * Batch update KYC statuses (for efficiency)
     */
    function batchUpdateKYC(
        string[] memory dids,
        bool[] memory verified,
        uint256[] memory limits
    ) external onlyOwner {
        require(
            dids.length == verified.length && verified.length == limits.length,
            "Array lengths must match"
        );
        
        for (uint i = 0; i < dids.length; i++) {
            verifiedDIDs[dids[i]] = verified[i];
            kycLimits[dids[i]] = limits[i];
            
            emit KYCVerificationUpdated(dids[i], verified[i], limits[i]);
        }
    }
    
    /**
     * Emergency stop for large transactions
     */
    function emergencyPause() external onlyOwner {
        // In full implementation, would pause all transactions
        // For demo, just emit event
        emit KYCVerificationUpdated("EMERGENCY", false, 0);
    }
    
    /**
     * Withdraw contract balance (owner only)
     */
    function withdraw() external onlyOwner {
        payable(owner).transfer(address(this).balance);
    }
}