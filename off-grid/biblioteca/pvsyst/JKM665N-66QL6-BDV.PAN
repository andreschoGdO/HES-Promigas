PVObject_=pvModule
  Version=8.0.18
  Flags=$00900043

  PVObject_Commercial=pvCommercial
    Comment=JINKOSOLAR
    Flags=$0041
    Manufacturer=Jinkosolar 2025
    Model=JKM665N-66QL6-BDV
    DataSource=SGS Lab 2025
    YearBeg=2025
    Width=1.134
    Height=2.382
    Depth=0.030
    Weight=32.500
    NPieces=0
    PriceDate=16/01/21 15:55
    Currency=EUR
    Remarks, Count=5
      Str_1=Frame:aluminum
      Str_2=Structure:
      Str_3=connections:
      Str_4
      Str_5
    End of Remarks
  End of PVObject pvCommercial

  Technol=mtSiMono
  NCelS=66
  NCelP=2
  NDiode=3
  GRef=1000
  TRef=25.0
  PNom=665.0
  PNomTolLow=0.00
  PNomTolUp=3.00
  BifacialityFactor=0.850
  Isc=16.610
  Voc=50.80
  Imp=15.861
  Vmp=41.92
  muISC=7.54
  muVocSpec=-121.8
  muPmpReq=-0.260
  RShunt=4000
  Rp_0=160000
  Rp_Exp=5.50
  RSerie=0.198
  Gamma=1.088
  muGamma=-0.0003
  VMaxIEC=1500
  VMaxUL=1500
  Absorb=0.90
  ARev=3.200
  BRev=10.644
  RDiode=0.010
  VRevDiode=-0.70
  AirMassRef=1.500
  SandiaAMCorr=50.000
  RelEffic800=0.54
  RelEffic600=0.79
  RelEffic400=0.66
  RelEffic200=-0.97

  PVObject_IAM=pvIAM
    Flags=$00
    IAMMode=UserProfile
    IAMProfile=TCubicProfile
      NPtsMax=9
      NPtsEff=9
      LastCompile=$008D
      Mode=3
      Point_1=0.0,1.00000
      Point_2=30.0,1.00000
      Point_3=50.0,1.00000
      Point_4=60.0,0.99900
      Point_5=70.0,0.99400
      Point_6=75.0,0.97900
      Point_7=80.0,0.92500
      Point_8=85.0,0.72700
      Point_9=90.0,0.00000
    End of TCubicProfile
  End of PVObject pvIAM

  OperPoints, list of=7 tOperPoint
    Point_1=True,1100,25.0,-0.40,50.41,18.070,17.260,41.30,712.84
    Point_2=True,1000,25.0,0.00,50.31,16.430,15.710,41.40,650.39
    Point_3=True,800,25.0,0.54,49.94,13.150,12.580,41.60,523.33
    Point_4=True,600,25.0,0.79,49.31,9.860,9.450,41.64,393.50
    Point_5=True,400,25.0,0.66,48.63,6.570,6.310,41.52,261.99
    Point_6=True,200,25.0,-0.97,47.31,3.290,3.150,40.91,128.87
    Point_7=True,100,25.0,-3.72,46.11,1.640,1.570,39.90,62.64
  End of List OperPoints
End of PVObject pvModule
