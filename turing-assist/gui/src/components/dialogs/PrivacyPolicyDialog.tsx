import { XMarkIcon } from "@heroicons/react/24/outline";
import React, { useContext, useState } from "react";
import styled from "styled-components";
import {
  CloseButton,
  defaultBorderRadius,
  lightGray,
  vscBackground,
  vscForeground
} from "..";
import { IdeMessengerContext } from "../../context/IdeMessenger";

interface PrivacyPolicyDialogProps {
  open: boolean;
  onClose: () => void;
  onAccept: () => void;
}

const ScreenCover = styled.div`
  position: fixed;
  top: 0;
  left: 0;
  width: 100vw;
  height: 100vh;
  background-color: rgba(0, 0, 0, 0.8);
  z-index: 1000;
  display: flex;
  align-items: center;
  justify-content: center;
`;

const DialogContainer = styled.div`
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
`;

const Dialog = styled.div`
  color: ${vscForeground};
  background-color: ${vscBackground};
  border-radius: ${defaultBorderRadius};
  display: flex;
  flex-direction: column;
  border: 1px solid ${lightGray};
  margin: auto;
  word-wrap: break-word;
  max-width: 600px;
  max-height: 70vh;
  min-width: 400px;
  min-height: 200px;
`;

const DialogContent = styled.div`
  padding: 24px;
  overflow-y: auto;
  max-height: calc(70vh - 120px);
`;

const DialogFooter = styled.div`
  padding: 16px 24px;
  border-top: 1px solid ${lightGray};
  display: flex;
  justify-content: flex-end;
  gap: 12px;
`;

const Button = styled.button<{ variant?: 'primary' | 'secondary' }>`
  padding: 8px 16px;
  border-radius: 4px;
  border: 1px solid;
  cursor: pointer;
  font-size: 14px;
  font-weight: 500;
  transition: all 0.2s;
  
  ${props => props.variant === 'primary' ? `
    background-color: #0066cc;
    border-color: #0066cc;
    color: white;
    
    &:hover {
      background-color: #0052a3;
      border-color: #0052a3;
    }
  ` : `
    background-color: transparent;
    border-color: ${lightGray};
    color: ${vscForeground};
    
    &:hover {
      background-color: rgba(255, 255, 255, 0.1);
    }
  `}
`;

const Title = styled.h2`
  margin: 0 0 16px 0;
  font-size: 18px;
  font-weight: 600;
`;

const PrivacyPolicyDialog: React.FC<PrivacyPolicyDialogProps> = ({ 
  open, 
  onClose, 
  onAccept 
}) => {
  const [isChecked, setIsChecked] = useState(false);
  const ideMessenger = useContext(IdeMessengerContext);
  
  if (!open) {
    return null;
  }
  
  const handlePrivacyLinkClick = () => {
    // Use the custom message to open privacy policy in VSCode tab
    ideMessenger.post("cann-assist/openPrivacyPolicy", undefined);
  };
  
  const handleAccept = () => {
    if (isChecked) {
      onAccept();
    }
  };

  return (
    <ScreenCover onClick={onClose} style={{ 
      display: 'flex', 
      alignItems: 'center', 
      justifyContent: 'center',
      backgroundColor: 'rgba(0, 0, 0, 0.8)',
      zIndex: 1000
    }}>
      <DialogContainer onClick={(e) => e.stopPropagation()}>
        <Dialog>
          <CloseButton onClick={onClose}>
            <XMarkIcon className="h-5 w-5 hover:brightness-125" />
          </CloseButton>

          <DialogContent>
            <Title>隐私声明确认</Title>
            
            <div style={{ lineHeight: 1.6 }}>
              <p>您需要同意隐私声明才能继续使用CANN-ASSIST服务。</p>
              <p>点击同意即表示您已阅读并接受我们的隐私声明。</p>
              
              <div style={{ marginTop: '16px', display: 'flex', alignItems: 'center', gap: '8px' }}>
                <input
                  type="checkbox"
                  id="privacy-checkbox"
                  checked={isChecked}
                  onChange={(e) => setIsChecked(e.target.checked)}
                  style={{ 
                    width: '16px', 
                    height: '16px',
                    cursor: 'pointer'
                  }}
                />
                <label htmlFor="privacy-checkbox" style={{ cursor: 'pointer', userSelect: 'none' }}>
                  我已阅读并同意 
                  <a 
                    href="#" 
                    onClick={(e) => {
                      e.preventDefault();
                      handlePrivacyLinkClick();
                    }}
                    style={{ 
                      color: '#0066cc', 
                      textDecoration: 'underline',
                      cursor: 'pointer'
                    }}
                  >
                    CANN-ASSIST隐私声明
                  </a>
                </label>
              </div>
            </div>
          </DialogContent>

          <DialogFooter>
            <Button variant="secondary" onClick={onClose}>
              取消
            </Button>
            <Button 
              variant="primary" 
              onClick={handleAccept}
              disabled={!isChecked}
              style={{
                opacity: isChecked ? 1 : 0.6,
                cursor: isChecked ? 'pointer' : 'not-allowed'
              }}
            >
              同意
            </Button>
          </DialogFooter>
        </Dialog>
      </DialogContainer>
    </ScreenCover>
  );
};

export default PrivacyPolicyDialog;